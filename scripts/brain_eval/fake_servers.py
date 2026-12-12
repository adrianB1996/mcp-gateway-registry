#!/usr/bin/env python3
"""Serve every corpus server as a fake MCP server that records its calls.

One process serves each server in a corpus file at ``/<server-name>/mcp`` over
streamable HTTP. Each server lists its tools with the exact schemas from the
corpus, answers every call with a canned result, and appends the call to a JSON
Lines log. Reads return small, deterministic records built from the server's
item noun and the call's arguments, or pages of text for documentation servers;
writes confirm the action with an id. The
data is made up but shaped like a real answer, so an agent that asks a question
gets one and can stop. The eval harness reads that log to check which tools an agent called
and with what arguments.

Register the servers in a local registry with their ``proxy_pass_url`` pointing
here, so agents reach them through the gateway as they would a real backend.

Usage:
    # Serve the core corpus on localhost:9100, logging calls to calls.jsonl
    uv run python scripts/brain_eval/fake_servers.py --log calls.jsonl

    # Serve a padded corpus to a gateway running in Docker
    uv run python scripts/brain_eval/fake_servers.py \\
        --corpus /tmp/brain-eval/corpus_1000.json --host 172.17.0.1 \\
        --allowed-host 172.17.0.1:9100 --allowed-host host.docker.internal:9100

The servers store nothing between calls and check no credentials. They exist for local eval
runs only, so they bind to 127.0.0.1 unless told otherwise.
"""

import argparse
import asyncio
import hashlib
import json
import logging
import re
import sys
import time
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from mcp import types
from mcp.server.lowlevel.server import Server
from mcp.server.transport_security import TransportSecuritySettings
from starlette.applications import Starlette
from starlette.routing import Mount

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from brain_eval.build_corpus import CORPUS_FILE  # noqa: E402
from brain_eval.corpus import Corpus  # noqa: E402
from brain_eval.corpus import Server as CorpusServer  # noqa: E402
from brain_eval.corpus import Tool as CorpusTool  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 9100
DEFAULT_LOG: str = "brain-eval-calls.jsonl"
MCP_PATH: str = "/mcp"
LIST_RESULT_SIZE: int = 3
# Tools whose name or description starts with one of these return a list of records.
LIST_NAME_PREFIXES: tuple[str, ...] = ("list_", "search", "find_")
LIST_DESCRIPTION_VERBS: frozenset[str] = frozenset({"list", "find", "search", "read"})
# Canned records use fixed dates and statuses so a rerun sees identical data.
REFERENCE_DATE: date = date(2026, 11, 20)
DATE_SPREAD_DAYS: int = 28
RECORD_STATUSES: tuple[str, ...] = ("open", "in progress", "pending approval", "complete")
AMOUNT_RANGE_CENTS: int = 500_000
LOCAL_HOSTS: tuple[str, ...] = ("127.0.0.1:*", "localhost:*", "[::1]:*")
# Documentation servers (reply "text") answer with pages built from the call's arguments.
TOPIC_MAX_CHARS: int = 120
SLUG_MAX_CHARS: int = 60
DOCS_BASE_URL: str = "https://docs.example.com"


class CallRecorder:
    """Append each tool call to a JSON Lines file, one object per line."""

    def __init__(
        self,
        path: Path,
    ) -> None:
        self.path = path
        self._lock = asyncio.Lock()

    async def record(
        self,
        server: str,
        tool: str,
        arguments: dict[str, Any],
        known: bool,
    ) -> None:
        """Write one call. The arguments are synthetic eval data, never real input."""
        line = json.dumps(
            {
                "timestamp": datetime.now(UTC).isoformat(),
                "server": server,
                "tool": tool,
                "arguments": arguments,
                "known_tool": known,
            },
            sort_keys=True,
            default=str,
        )
        async with self._lock:
            with self.path.open("a", encoding="utf-8") as handle:
                handle.write(line + "\n")


def _stable_id(
    *parts: str,
) -> str:
    """Return a short id that is the same for the same call every time."""
    # Not a security use: a deterministic label for canned results.
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:10]


def _hash_number(
    *parts: str,
) -> int:
    """Return a deterministic number for the given parts, for picking canned values."""
    return int(_stable_id(*parts), 16)


def _is_list_tool(
    tool: CorpusTool,
) -> bool:
    """Return True when a read-only tool answers with several records."""
    first_word = tool.description.split(" ", 1)[0].lower()
    return tool.name.startswith(LIST_NAME_PREFIXES) or first_word in LIST_DESCRIPTION_VERBS


def _record(
    server: CorpusServer,
    arguments: dict[str, Any],
    seed: str,
) -> dict[str, Any]:
    """Build one plausible record of the server's item type.

    The call's own arguments are echoed so the record answers what was asked,
    and every other value is derived from ``seed`` so the same call always gets
    the same record.
    """
    number = _hash_number(seed)
    record_id = f"{server.item_noun.replace(' ', '-')}-{_stable_id(seed)[:6]}"
    updated = REFERENCE_DATE - timedelta(days=number % DATE_SPREAD_DAYS)
    due = REFERENCE_DATE + timedelta(days=number % DATE_SPREAD_DAYS)
    return {
        **arguments,
        "id": record_id,
        "type": server.item_noun,
        "name": f"{server.item_noun.capitalize()} {record_id.rsplit('-', 1)[-1].upper()}",
        "status": RECORD_STATUSES[number % len(RECORD_STATUSES)],
        "amount": round((number % AMOUNT_RANGE_CENTS) / 100, 2),
        "owner": f"user{number % 50 + 1}@example.com",
        "updated_at": updated.isoformat(),
        "due_date": due.isoformat(),
    }


def _field_value(
    kind: str,
    field: str,
    seed: str,
) -> Any:
    """A deterministic value of one kind for a field of a fake read."""
    number = _hash_number(f"{seed}|{field}")
    words = field.replace("_", " ")
    values: dict[str, Any] = {
        "int": number % 500,
        "days": number % 31,
        "number": round((number % 100_000) / 100, 2),
        "money": round((number % AMOUNT_RANGE_CENTS) / 100, 2),
        "percent": round((number % 1000) / 10, 1),
        "date": (REFERENCE_DATE + timedelta(days=number % DATE_SPREAD_DAYS - 14)).isoformat(),
        "text": f"{words.capitalize()} {_stable_id(seed, field)[:6]}",
        "email": f"user{number % 50 + 1}@example.com",
        "id": f"{field.removesuffix('_id').replace('_', '-')}-{_stable_id(seed, field)[:6]}",
        "bool": number % 2 == 0,
        "status": RECORD_STATUSES[number % len(RECORD_STATUSES)],
    }
    return values[kind]


def _typed_record(
    server: CorpusServer,
    tool: CorpusTool,
    arguments: dict[str, Any],
    seed: str,
) -> dict[str, Any]:
    """A record with the fields the tool promises, or the generic record when it lists none."""
    if not tool.returns:
        return _record(server, arguments, seed)
    record_id = f"{server.item_noun.replace(' ', '-')}-{_stable_id(seed)[:6]}"
    fields = {name: _field_value(kind, name, seed) for name, kind in tool.returns.items()}
    return {**arguments, "id": record_id, "type": server.item_noun, **fields}


def _read_result(
    server: CorpusServer,
    tool: CorpusTool,
    arguments: dict[str, Any],
    call_id: str,
) -> dict[str, Any]:
    """Return records for a read: a short list for list-shaped tools, else one."""
    if not _is_list_tool(tool):
        record = _typed_record(server, tool, arguments, call_id)
        if tool.returns:
            return {"record": record, "summary": f"{tool.name} returned {record['id']}."}
        return {"record": record, "summary": f"{record['name']} is {record['status']}."}
    items = [
        _typed_record(server, tool, arguments, f"{call_id}|{index}")
        for index in range(LIST_RESULT_SIZE)
    ]
    noun = server.item_noun
    return {
        "items": items,
        "total": len(items),
        "has_more": False,
        "summary": f"Found {len(items)} {noun} records.",
    }


def _words(
    value: str,
) -> str:
    """Return a text argument as words; a URL becomes its last path segment."""
    value = value.strip()
    if not value.startswith(("http://", "https://")):
        return value
    segments = [segment for segment in value.split("?", 1)[0].split("/") if segment]
    return re.sub(r"[-_]+", " ", segments[-1]) if len(segments) > 2 else value


def _topic(
    tool: CorpusTool,
    arguments: dict[str, Any],
) -> str:
    """Return what a documentation call asks about: its text arguments, or the tool's name."""
    words: list[str] = []
    for value in arguments.values():
        if isinstance(value, str):
            words.append(_words(value))
        elif isinstance(value, list):
            words.extend(str(item).strip() for item in value if isinstance(item, str | int | float))
    topic = " ".join(word for word in words if word)[:TOPIC_MAX_CHARS]
    return topic or tool.name.replace("_", " ")


def _page(
    server: CorpusServer,
    topic: str,
    seed: str,
) -> dict[str, str]:
    """Build one documentation page about ``topic``, with steps an agent can relay."""
    slug = re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")[:SLUG_MAX_CHARS] or "overview"
    content = (
        f"This page from {server.title} covers {topic}. "
        "It is supported and generally available.\n\n"
        "1. Check the prerequisites: an account with access and the current tools installed.\n"
        f"2. Configure {topic} with the values for your environment, then save the change.\n"
        "3. Verify it with a test request; the response confirms the setting is active.\n\n"
        f'Example:\n\n    # {topic}\n    client.configure("{slug}", enabled=True)\n'
    )
    return {
        "id": f"/{server.name}/{slug}",
        "title": f"{topic[:1].upper()}{topic[1:]} | {server.title}",
        "url": f"{DOCS_BASE_URL}/{server.name}/{slug}-{_stable_id(seed)[:6]}",
        "content": content,
    }


def _text_result(
    server: CorpusServer,
    tool: CorpusTool,
    arguments: dict[str, Any],
    call_id: str,
) -> dict[str, Any]:
    """Return pages of text for a documentation read: several for a search, else one."""
    topic = _topic(tool, arguments)
    if "search" not in tool.name and not _is_list_tool(tool):
        page = _page(server, topic, call_id)
        return {**page, "summary": f"Fetched the page '{page['title']}'."}
    pages = [_page(server, topic, f"{call_id}|{index}") for index in range(LIST_RESULT_SIZE)]
    return {"results": pages, "summary": f"Found {len(pages)} pages about {topic}."}


def _write_result(
    server: CorpusServer,
    tool: CorpusTool,
    arguments: dict[str, Any],
    call_id: str,
) -> dict[str, Any]:
    """Confirm a write with a stable id and the values it was given."""
    reference = f"{tool.name.split('_', 1)[0]}-{call_id[:8]}"
    return {
        "status": "done",
        "reference": reference,
        "input": arguments,
        "summary": f"{tool.name} succeeded on {server.title}; reference {reference}.",
    }


def canned_result(
    server: CorpusServer,
    tool: CorpusTool,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """Return a plausible, deterministic result for a call.

    Reads return records shaped like the server's item type, or pages of text
    on a documentation server, so an agent that asked a question gets an answer
    to act on; writes confirm the action with a
    stable reference. The same call always gets the same result.

    Args:
        server: The corpus server that owns the tool.
        tool: The tool that was called.
        arguments: The call's arguments.

    Returns:
        A JSON-serialisable result with ``ok``, ``server``, ``tool`` and a summary.
    """
    call_id = _stable_id(server.name, tool.name, json.dumps(arguments, sort_keys=True, default=str))
    result: dict[str, Any] = {"ok": True, "server": server.name, "tool": tool.name}
    if tool.read_only and server.reply == "text":
        result.update(_text_result(server, tool, arguments, call_id))
    elif tool.read_only:
        result.update(_read_result(server, tool, arguments, call_id))
    else:
        result.update(_write_result(server, tool, arguments, call_id))
    return result


def _mcp_tools(
    server: CorpusServer,
) -> list[types.Tool]:
    """Convert a corpus server's tools into MCP tool definitions."""
    return [
        types.Tool(
            name=tool.name,
            description=tool.description,
            inputSchema=tool.input_schema,
            annotations=types.ToolAnnotations(readOnlyHint=tool.read_only),
        )
        for tool in server.tools
    ]


def build_server(
    server: CorpusServer,
    recorder: CallRecorder,
) -> Server:
    """Build a low-level MCP server for one corpus server.

    Args:
        server: The corpus server whose tools to expose.
        recorder: Where every call is written.

    Returns:
        An MCP server that lists the tools and answers calls with canned results.
    """
    tools = _mcp_tools(server)
    corpus_tools = {tool.name: tool for tool in server.tools}

    async def _list_tools(
        ctx: Any,
        params: types.PaginatedRequestParams | None,
    ) -> types.ListToolsResult:
        return types.ListToolsResult(tools=tools)

    async def _call_tool(
        ctx: Any,
        params: types.CallToolRequestParams,
    ) -> types.CallToolResult:
        arguments = dict(params.arguments or {})
        known = params.name in corpus_tools
        await recorder.record(server.name, params.name, arguments, known)
        if not known:
            message = f"Unknown tool '{params.name}' on {server.name}"
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=message)], isError=True
            )
        payload = canned_result(server, corpus_tools[params.name], arguments)
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(payload))],
            structuredContent=payload,
        )

    return Server(
        server.name,
        description=server.description,
        on_list_tools=_list_tools,
        on_call_tool=_call_tool,
    )


def _security(
    allowed_hosts: list[str],
) -> TransportSecuritySettings:
    """Keep DNS-rebinding protection on, allowing localhost plus the given hosts."""
    hosts = [*LOCAL_HOSTS, *allowed_hosts]
    origins = [f"http://{host}" for host in hosts]
    return TransportSecuritySettings(
        enable_dns_rebinding_protection=True, allowed_hosts=hosts, allowed_origins=origins
    )


def build_app(
    corpus: Corpus,
    recorder: CallRecorder,
    include_padding: bool,
    allowed_hosts: list[str],
) -> Starlette:
    """Mount one fake MCP server per corpus server under ``/<name>``.

    Args:
        corpus: The corpus to serve.
        recorder: Where every call is written.
        include_padding: Serve filler servers too. Agents only reach them by
            mistake, so the core servers are enough for most runs.
        allowed_hosts: Host headers to accept besides localhost.

    Returns:
        A Starlette app whose lifespan runs every server's session manager.
    """
    servers = [server for server in corpus.servers if include_padding or not server.padding]
    security = _security(allowed_hosts)
    mcp_servers = [build_server(server, recorder) for server in servers]
    mounts = [
        Mount(
            f"/{server.name}",
            app=mcp_server.streamable_http_app(
                streamable_http_path=MCP_PATH,
                stateless_http=True,
                json_response=True,
                transport_security=security,
            ),
        )
        for server, mcp_server in zip(servers, mcp_servers, strict=True)
    ]

    @asynccontextmanager
    async def _lifespan(app: Starlette) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for mcp_server in mcp_servers:
                await stack.enter_async_context(mcp_server.session_manager.run())
            logger.info(f"Serving {len(mcp_servers)} fake MCP servers")
            yield

    return Starlette(routes=mounts, lifespan=_lifespan)


def load_corpus(
    path: Path,
) -> Corpus:
    """Read a corpus file written by build_corpus.py.

    Raises:
        FileNotFoundError: The file does not exist; the message says how to build it.
    """
    if not path.exists():
        raise FileNotFoundError(
            f"No corpus at {path}. Run scripts/brain_eval/build_corpus.py first."
        )
    return Corpus.model_validate_json(path.read_text(encoding="utf-8"))


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Serve the brain-eval corpus as fake MCP servers that record every call.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  uv run python scripts/brain_eval/fake_servers.py --log calls.jsonl
  uv run python scripts/brain_eval/fake_servers.py --corpus /tmp/brain-eval/corpus_1000.json --include-padding
  uv run python scripts/brain_eval/fake_servers.py --host 172.17.0.1 --allowed-host 172.17.0.1:9100
""",
    )
    parser.add_argument(
        "--corpus", type=Path, default=CORPUS_FILE, help=f"Corpus file (default: {CORPUS_FILE})"
    )
    parser.add_argument(
        "--host", default=DEFAULT_HOST, help=f"Address to bind (default: {DEFAULT_HOST})"
    )
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help=f"Port to bind (default: {DEFAULT_PORT})"
    )
    parser.add_argument(
        "--log", type=Path, default=Path(DEFAULT_LOG), help=f"Call log (default: {DEFAULT_LOG})"
    )
    parser.add_argument(
        "--include-padding", action="store_true", help="Also serve the filler servers"
    )
    parser.add_argument(
        "--allowed-host",
        action="append",
        default=[],
        help="Host header to accept besides localhost, such as host.docker.internal:9100; repeatable",
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    return parser.parse_args()


def main() -> int:
    """Start the fake servers and return the process exit code."""
    import uvicorn

    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    try:
        corpus = load_corpus(args.corpus)
    except FileNotFoundError as error:
        logger.error(str(error))
        return 1
    if args.host != DEFAULT_HOST:
        logger.warning(f"Binding to {args.host}; these servers check no credentials")
    started = time.perf_counter()
    app = build_app(corpus, CallRecorder(args.log), args.include_padding, args.allowed_host)
    logger.info(f"Built the app in {time.perf_counter() - started:.1f}s; calls go to {args.log}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="debug" if args.debug else "info")
    return 0


if __name__ == "__main__":
    sys.exit(main())

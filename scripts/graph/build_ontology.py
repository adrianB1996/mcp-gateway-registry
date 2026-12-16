#!/usr/bin/env python3
"""Extract the ontology from a registry snapshot with a local model.

Step 2 of the plan: one call per server (all its tools at once) and one per
skill, each reply constrained to a JSON schema, checked, and retried when it
fails. Replies are cached by the SHA-256 of the model, the prompt version and
the item's text, so a rebuild only calls the model for what changed.

The builder reads only the snapshot (the plan's leakage rule).

Usage:
    # Extract the core corpus snapshot with the default local model
    uv run python scripts/graph/build_ontology.py \\
        --snapshot .scratchpad/graph/snapshot-core.json \\
        --output .scratchpad/graph/extraction-core.json

    # Try a few servers first, with another model
    uv run python scripts/graph/build_ontology.py --snapshot ... --output ... \\
        --model qwen3:14b --limit 3
"""

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path
from typing import get_args

import httpx
from pydantic import BaseModel, ValidationError

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.snapshot import (  # noqa: E402
    SnapshotServer,
    SnapshotSkill,
    load_snapshot,
)
from registry.graph.models import (  # noqa: E402
    ONTOLOGY_VERSION,
    DomainName,
    ServerExtraction,
    SkillExtraction,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

# 2: thinking off; with it on, gemma4 can spend every token reasoning and answer nothing.
# 3: tool names fixed by an enum in the schema (finding 5), domains from a fixed list.
# 4: the domain list is written into the instructions; a schema enum alone gave "other" for all.
PROMPT_VERSION: str = "4"
DEFAULT_MODEL: str = "gemma4:12b"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
DEFAULT_CACHE_DIR: Path = _REPO_ROOT / ".scratchpad" / "graph" / "cache"
MAX_ATTEMPTS: int = 3
# Ollama's default context is too short for servers with 30 or more tools.
# A larger context does not change the reply to a prompt that already fit.
CONTEXT_TOKENS: int = 16384
REQUEST_TIMEOUT_SECONDS: float = 600.0
MAX_DESCRIPTION_CHARS: int = 1200
MAX_SKILL_BODY_CHARS: int = 6000

SERVER_INSTRUCTIONS: str = """You describe one MCP server for a search index.
Return JSON only, matching the schema.
- system: the product the server fronts, as its vendor names it (for example "GitHub").
- capabilities: one to three kinds of system, generic, lower case (for example "crm", "project tracker").
- domain: the business area, exactly one of: {domains}. Use "other" only if none fits.
- scope: "main" unless the name or description says the server covers one region, business unit,
  sandbox or legacy archive; then that, in a few words. is_main_instance: false for those.
- tools: one entry per tool listed below, with tool_name exactly as given, in the same order.
  For each tool first write up to three short example_requests a user might make that this tool
  answers, then one to four actions as verb and object ("refund payment", "list open tickets"),
  the business entities it works on ("invoice"), and effect: "writes" if it creates, changes,
  sends or deletes anything, else "reads".
Use only what the text says. Do not invent tools.""".format(
    domains=", ".join(f'"{name}"' for name in get_args(DomainName))
)

SKILL_INSTRUCTIONS: str = """You describe one agent skill for a search index.
Return JSON only, matching the schema.
- actions: one to six verb and object phrases for what the skill does ("reconcile invoices").
- capabilities: kinds of system it needs, generic, lower case ("crm", "data warehouse").
- inputs and outputs: the business objects it takes and produces.
- named_tools: every tool or server name the text mentions, exactly as written, in order.
Use only what the text says."""


class ExtractionError(Exception):
    """Raised when the model gives no valid reply after every attempt."""


def _trim(
    text: str,
    limit: int,
) -> str:
    return text if len(text) <= limit else text[:limit] + " ..."


def server_prompt(
    server: SnapshotServer,
) -> str:
    """Render the text the model sees for one server."""
    lines = [
        f"Server name: {server.name}",
        f"Title: {server.title}",
        f"Description: {_trim(server.description, MAX_DESCRIPTION_CHARS)}",
        f"Tags: {', '.join(server.tags) or 'none'}",
        "Tools:",
    ]
    for tool in server.tools:
        params = ", ".join(sorted((tool.input_schema.get("properties") or {}).keys()))
        lines.append(f"- {tool.name}({params}): {_trim(tool.description, MAX_DESCRIPTION_CHARS)}")
    return "\n".join(lines)


def skill_prompt(
    skill: SnapshotSkill,
) -> str:
    """Render the text the model sees for one skill."""
    return (
        f"Skill name: {skill.name}\nDescription: {skill.description}\n"
        f"Body:\n{_trim(skill.body, MAX_SKILL_BODY_CHARS)}"
    )


def cache_key(
    model: str,
    kind: str,
    prompt: str,
) -> str:
    """Return the cache key for one call."""
    material = json.dumps([PROMPT_VERSION, ONTOLOGY_VERSION, model, kind, prompt])
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def server_schema(
    server: SnapshotServer,
) -> dict:
    """The reply schema for one server, with its tool names as the only allowed values.

    Without this the model sometimes tidied names (``get_longevity`` written as
    ``longevity``) and the reply failed the check every time (finding 5).
    """
    schema = ServerExtraction.model_json_schema()
    names = [tool.name for tool in server.tools]
    schema["$defs"]["ToolExtraction"]["properties"]["tool_name"]["enum"] = names
    schema["properties"]["tools"]["minItems"] = len(names)
    schema["properties"]["tools"]["maxItems"] = len(names)
    return schema


def check_server_reply(
    server: SnapshotServer,
    reply: ServerExtraction,
) -> None:
    """Raise ValueError unless the reply covers exactly the server's tools."""
    expected = [tool.name for tool in server.tools]
    got = [tool.tool_name for tool in reply.tools]
    if sorted(expected) != sorted(got):
        missing = sorted(set(expected) - set(got))
        extra = sorted(set(got) - set(expected))
        raise ValueError(f"tool names differ: missing {missing}, extra {extra}")


class OllamaClient:
    """A minimal client for Ollama's chat endpoint with schema-bound output."""

    def __init__(
        self,
        model: str,
        base_url: str,
    ) -> None:
        self.model = model
        self._http = httpx.Client(base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS)

    def chat_json(
        self,
        instructions: str,
        prompt: str,
        schema: dict,
    ) -> str:
        """Return the model's reply text for one schema-bound request."""
        response = self._http.post(
            "/api/chat",
            json={
                "model": self.model,
                "stream": False,
                "think": False,
                "format": schema,
                "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS},
                "messages": [
                    {"role": "system", "content": instructions},
                    {"role": "user", "content": prompt},
                ],
            },
        )
        response.raise_for_status()
        body = response.json()
        if body.get("done_reason") == "length":
            logger.warning(f"reply cut at the token limit after {body.get('eval_count')} tokens")
        return body["message"]["content"]


def _extract(
    client: OllamaClient,
    cache_dir: Path,
    kind: str,
    instructions: str,
    prompt: str,
    model_cls: type[BaseModel],
    check: object = None,
    schema: dict | None = None,
) -> tuple[BaseModel, dict]:
    """Return a checked reply, from the cache or the model, and call stats."""
    key = cache_key(client.model, kind, prompt)
    cached = cache_dir / f"{key}.json"
    if cached.exists():
        return model_cls.model_validate_json(cached.read_text(encoding="utf-8")), {
            "cached": True,
            "attempts": 0,
        }
    schema = schema or model_cls.model_json_schema()
    last_error = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            text = client.chat_json(instructions, prompt, schema)
        except httpx.HTTPStatusError as e:
            raise ExtractionError(
                f"{kind}: model refused the request: {e.response.text[:300]}"
            ) from e
        try:
            reply = model_cls.model_validate_json(text)
            if check:
                check(reply)
        except (ValidationError, ValueError) as e:
            last_error = str(e)[:500]
            logger.warning(f"{kind} attempt {attempt} failed: {last_error}")
            continue
        cache_dir.mkdir(parents=True, exist_ok=True)
        cached.write_text(reply.model_dump_json(indent=1), encoding="utf-8")
        return reply, {"cached": False, "attempts": attempt}
    raise ExtractionError(f"{kind}: no valid reply in {MAX_ATTEMPTS} attempts: {last_error}")


def _extract_servers(
    client: OllamaClient,
    cache_dir: Path,
    servers: list[SnapshotServer],
) -> tuple[dict[str, dict], list[dict], list[int]]:
    results, failures, attempts = {}, [], []
    for index, server in enumerate(servers, start=1):
        start = time.time()
        try:
            reply, stats = _extract(
                client,
                cache_dir,
                "server",
                SERVER_INSTRUCTIONS,
                server_prompt(server),
                ServerExtraction,
                check=lambda reply, server=server: check_server_reply(server, reply),
                schema=server_schema(server),
            )
        except ExtractionError as e:
            failures.append({"kind": "server", "id": server.id, "error": str(e)})
            logger.error(str(e))
            continue
        results[server.id] = reply.model_dump(mode="json")
        attempts.append(stats["attempts"])
        logger.info(
            f"[{index}/{len(servers)}] server {server.id}: {len(server.tools)} tools, "
            f"{stats}, {time.time() - start:.1f}s"
        )
    return results, failures, attempts


def _extract_skills(
    client: OllamaClient,
    cache_dir: Path,
    skills: list[SnapshotSkill],
) -> tuple[dict[str, dict], list[dict], list[int]]:
    results, failures, attempts = {}, [], []
    for index, skill in enumerate(skills, start=1):
        try:
            reply, stats = _extract(
                client, cache_dir, "skill", SKILL_INSTRUCTIONS, skill_prompt(skill), SkillExtraction
            )
        except ExtractionError as e:
            failures.append({"kind": "skill", "id": skill.id, "error": str(e)})
            logger.error(str(e))
            continue
        results[skill.id] = reply.model_dump(mode="json")
        attempts.append(stats["attempts"])
        logger.info(f"[{index}/{len(skills)}] skill {skill.id}: {stats}")
    return results, failures, attempts


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Extract the ontology from a registry snapshot with a local model",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default=os.getenv("GRAPH_BUILDER_MODEL", DEFAULT_MODEL))
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL))
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument(
        "--limit", type=int, default=0, help="Only the first N servers and skills; 0 means all"
    )
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args()


def main() -> int:
    """Run the extraction and write one JSON file with every reply."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    snapshot, snapshot_sha = load_snapshot(args.snapshot)
    servers, skills = snapshot.servers, snapshot.skills
    if args.limit:
        servers, skills = servers[: args.limit], skills[: args.limit]
    logger.info(
        f"Model {args.model}, prompt v{PROMPT_VERSION}, snapshot {snapshot_sha[:12]}: "
        f"{len(servers)} servers, {len(skills)} skills"
    )
    start = time.time()
    client = OllamaClient(args.model, args.ollama_url)
    server_results, server_failures, server_attempts = _extract_servers(
        client, args.cache_dir, servers
    )
    skill_results, skill_failures, skill_attempts = _extract_skills(client, args.cache_dir, skills)
    attempts = server_attempts + skill_attempts
    fresh = [a for a in attempts if a > 0]
    summary = {
        "servers_ok": len(server_results),
        "skills_ok": len(skill_results),
        "failures": len(server_failures) + len(skill_failures),
        "fresh_calls": len(fresh),
        "first_try_share": round(sum(a == 1 for a in fresh) / len(fresh), 3) if fresh else None,
        "seconds": round(time.time() - start, 1),
    }
    output = {
        "model": args.model,
        "prompt_version": PROMPT_VERSION,
        "ontology_version": ONTOLOGY_VERSION,
        "snapshot_sha256": snapshot_sha,
        "summary": summary,
        "servers": server_results,
        "skills": skill_results,
        "failures": server_failures + skill_failures,
    }
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(output, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    logger.info(f"Summary:\n{json.dumps(summary, indent=2)}")
    return 1 if output["failures"] else 0


if __name__ == "__main__":
    sys.exit(main())

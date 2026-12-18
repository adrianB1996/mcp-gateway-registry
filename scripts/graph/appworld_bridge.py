#!/usr/bin/env python3
"""Serve each AppWorld app as its own MCP server, for the graph search eval.

AppWorld (https://github.com/StonyBrookNLP/appworld) ships one MCP server for
all its apps, and its 0.1.3 release cannot install next to the MCP SDK. The
eval needs one server per app, registered in the registry among the real
servers, so the agent has to find the right app by search. This bridge reads
AppWorld's API docs from the local data folder and mounts one MCP server per
app under ``/aw-<app>/mcp``, the name the eval corpus gives it
(``appworld_corpus.py``). A tool call becomes the same HTTP request AppWorld's
own client sends (``appworld/requester.py``): path parameters go into the
path, ``access_token`` becomes a bearer header, GET sends a query string,
the login route a form, and every other method a JSON body.

The ``api_docs`` app is left out: finding the right API is the search's job.

The API server (``appworld serve apis``) runs in Docker and holds one task's
world at a time; the eval runner loads and scores each task through
AppWorld's environment server.

AppWorld's data is licensed for redistribution only in encrypted form, so the
docs are read at run time from the git-ignored scratchpad, never copied here.

Usage:
    uv run python scripts/graph/appworld_bridge.py \\
        --docs .scratchpad/appworld/root/data/api_docs \\
        --apis-url http://127.0.0.1:9000 --port 9300 \\
        --allowed-host host.docker.internal:9300 \\
        --log .scratchpad/appworld/bridge-calls.jsonl
"""

import argparse
import asyncio
import json
import logging
import sys
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from pathlib import Path
from typing import Any

import httpx
from mcp import types
from mcp.server.lowlevel.server import Server
from starlette.applications import Starlette
from starlette.routing import Mount

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from brain_eval.fake_servers import (  # noqa: E402
    MCP_PATH,
    CallRecorder,
    _security,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_PORT: int = 9300
SERVER_PREFIX: str = "aw-"
DEFAULT_APIS_URL: str = "http://127.0.0.1:9000"
SKIPPED_APPS: frozenset[str] = frozenset({"api_docs"})
LOGIN_PATH_MARK: str = "auth/token"
REQUEST_TIMEOUT_SECONDS: float = 60.0
# What AppWorld's client returns for 400, 404 and 405 (requester.response_to_json).
NOT_ALLOWED_MESSAGE: str = (
    "The API is not available or the method is not allowed. "
    "Check the path parameters and the request method."
)


def load_apps(
    docs_dir: Path,
) -> dict[str, dict[str, Any]]:
    """Read every app's APIs: the call route and the tool definition.

    Returns:
        ``{app: {"description": str, "apis": {api: {"method", "path", "tool"}}}}``.
    """
    apps: dict[str, dict[str, Any]] = {}
    for doc_file in sorted((docs_dir / "standard").glob("*.json")):
        app = doc_file.stem
        if app in SKIPPED_APPS:
            continue
        routes = json.loads(doc_file.read_text(encoding="utf-8"))
        calls = json.loads((docs_dir / "function_calling" / doc_file.name).read_text("utf-8"))
        apis = {}
        for call in calls:
            function = call["function"]
            name = function["name"].split("__", 1)[1]
            route = routes[name]
            apis[name] = {
                "method": route["method"].upper(),
                "path": route["path"],
                "tool": types.Tool(
                    name=name,
                    description=function.get("description", ""),
                    inputSchema=function.get("parameters") or {"type": "object", "properties": {}},
                    annotations=types.ToolAnnotations(readOnlyHint=route["method"] == "GET"),
                ),
            }
        apps[app] = {"apis": apis}
    return apps


def build_request(
    apis_url: str,
    method: str,
    path: str,
    arguments: dict[str, Any],
) -> dict[str, Any]:
    """The httpx request for one call, built as AppWorld's own client builds it."""
    data = dict(arguments)
    for name in list(data):
        if "{" + name + "}" in path:
            path = path.replace("{" + name + "}", str(data.pop(name)))
    headers = {}
    token = data.pop("access_token", None)
    if token:
        headers["Authorization"] = f"Bearer {token}"
    request: dict[str, Any] = {"method": method, "url": apis_url + path, "headers": headers}
    if method == "GET":
        request["params"] = data
    elif LOGIN_PATH_MARK in path:
        request["data"] = data
    else:
        request["json"] = data
    return request


def _response_payload(
    response: httpx.Response,
) -> tuple[Any, bool]:
    """The response as AppWorld's client reads it, and whether it is an error."""
    if response.status_code == 200:
        return response.json(), False
    if response.status_code in (400, 404, 405):
        return {"message": NOT_ALLOWED_MESSAGE}, True
    try:
        payload = response.json()
    except json.JSONDecodeError:
        payload = {"message": response.text}
    if isinstance(payload, dict) and list(payload) == ["detail"]:
        payload = payload["detail"]
    return payload, True


def _build_server(
    app: str,
    apis: dict[str, dict[str, Any]],
    client: httpx.AsyncClient,
    apis_url: str,
    recorder: CallRecorder,
    one_at_a_time: asyncio.Lock,
) -> Server:
    tools = [api["tool"] for api in apis.values()]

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
        known = params.name in apis
        await recorder.record(
            app,
            params.name,
            {k: v for k, v in arguments.items() if k not in ("access_token", "password")},
            known,
        )
        if not known:
            text = f"Unknown tool '{params.name}' on {app}"
            return types.CallToolResult(
                content=[types.TextContent(type="text", text=text)], isError=True
            )
        api = apis[params.name]
        request = build_request(apis_url, api["method"], api["path"], arguments)
        try:
            # AppWorld's API server breaks on concurrent requests (a SQLite
            # connection used across threads), and its own client calls one at
            # a time, so agents' parallel tool calls are queued here.
            async with one_at_a_time:
                response = await client.request(**request)
            payload, is_error = _response_payload(response)
        except httpx.HTTPError as error:
            logger.error(f"{app}/{params.name} failed: {error}")
            payload, is_error = {"message": f"Request failed: {error}"}, True
        return types.CallToolResult(
            content=[types.TextContent(type="text", text=json.dumps(payload, default=str))],
            isError=is_error,
        )

    return Server(app, on_list_tools=_list_tools, on_call_tool=_call_tool)


def build_app(
    apps: dict[str, dict[str, Any]],
    apis_url: str,
    recorder: CallRecorder,
    allowed_hosts: list[str],
) -> Starlette:
    """Mount one MCP server per AppWorld app under ``/aw-<app>``."""
    client = httpx.AsyncClient(timeout=REQUEST_TIMEOUT_SECONDS)
    security = _security(allowed_hosts)
    one_at_a_time = asyncio.Lock()
    servers = {
        app: _build_server(app, info["apis"], client, apis_url, recorder, one_at_a_time)
        for app, info in apps.items()
    }
    mounts = [
        Mount(
            f"/{SERVER_PREFIX}{app}",
            app=server.streamable_http_app(
                streamable_http_path=MCP_PATH,
                stateless_http=True,
                json_response=True,
                transport_security=security,
            ),
        )
        for app, server in servers.items()
    ]

    @asynccontextmanager
    async def _lifespan(starlette_app: Starlette) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            for server in servers.values():
                await stack.enter_async_context(server.session_manager.run())
            logger.info(f"Serving {len(servers)} AppWorld apps, APIs at {apis_url}")
            yield
            await client.aclose()

    return Starlette(routes=mounts, lifespan=_lifespan)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Serve each AppWorld app as an MCP server (eval only)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--docs", type=Path, required=True, help="AppWorld data/api_docs folder")
    parser.add_argument("--apis-url", default=DEFAULT_APIS_URL)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--allowed-host", action="append", default=[])
    parser.add_argument("--log", type=Path, required=True, help="JSONL file for every call")
    return parser.parse_args()


def main() -> int:
    """Start the bridge."""
    import uvicorn

    args = _parse_args()
    apps = load_apps(args.docs)
    logger.info(f"{len(apps)} apps, {sum(len(a['apis']) for a in apps.values())} APIs")
    app = build_app(apps, args.apis_url.rstrip("/"), CallRecorder(args.log), args.allowed_host)
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


if __name__ == "__main__":
    sys.exit(main())

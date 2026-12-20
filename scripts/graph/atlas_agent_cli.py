#!/usr/bin/env python3
"""The agent's only way to reach tools in agent test 4: search, list, call and answer.

Standard library only, so it runs with any Python, without the project's environment.

Usage:
    python scripts/graph/atlas_agent_cli.py --run RUN_ID search "what the tool should do"
    python scripts/graph/atlas_agent_cli.py --run RUN_ID tools
    python scripts/graph/atlas_agent_cli.py --run RUN_ID call TOOL '{"name": "value"}'
    python scripts/graph/atlas_agent_cli.py --run RUN_ID answer <<'EOF'
    the final answer
    EOF
"""

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

SERVICE_URL: str = "http://127.0.0.1:8765"
TIMEOUT_SECONDS: float = 300.0


def _request(
    path: str,
    body: dict | None,
) -> str:
    data = None if body is None else json.dumps(body).encode("utf-8")
    request = urllib.request.Request(  # noqa: S310 - fixed local service URL
        f"{SERVICE_URL}{path}",
        data=data,
        headers={"Content-Type": "application/json"},
        method="GET" if body is None else "POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310 - fixed local service URL
            return json.loads(response.read().decode("utf-8"))["text"]
    except urllib.error.HTTPError as error:
        return f"Error: {error.read().decode('utf-8', 'replace')}"


def _undo_path_conversion(tool: str) -> str:
    """Git Bash on Windows turns "/a/b" into "C:/Program Files/Git/a/b"; undo that."""
    if len(tool) < 3 or tool[1:3] != ":/":
        return tool
    parts = tool.split("/")
    for index in range(1, len(parts)):
        root = Path("/".join(parts[:index]))
        if (root / "usr" / "bin").is_dir():
            return "/" + "/".join(parts[index:])
    return tool


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Search, list, call tools and answer")
    parser.add_argument("--run", required=True, help="The run id you were given")
    commands = parser.add_subparsers(dest="command", required=True)
    search = commands.add_parser("search", help="Find tools for what you need to do")
    search.add_argument("query")
    commands.add_parser("tools", help="List the tools you were given")
    call = commands.add_parser("call", help="Call a tool")
    call.add_argument("tool")
    call.add_argument("arguments", nargs="?", default="{}", help="JSON object")
    commands.add_parser("answer", help="Submit the final answer, read from standard input")
    return parser.parse_args()


def main() -> int:
    """Send one command to the tool service and print its reply."""
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    args = _parse_args()
    base = f"/runs/{args.run}"
    if args.command == "search":
        print(_request(f"{base}/search", {"query": args.query}))
    elif args.command == "tools":
        print(_request(f"{base}/tools", None))
    elif args.command == "call":
        try:
            arguments = json.loads(args.arguments)
        except json.JSONDecodeError as error:
            print(f"Error: the arguments are not a JSON object: {error}")
            return 1
        tool = _undo_path_conversion(args.tool)
        print(_request(f"{base}/call", {"tool": tool, "arguments": arguments}))
    else:
        print(_request(f"{base}/answer", {"answer": sys.stdin.read()}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

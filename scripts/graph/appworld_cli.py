#!/usr/bin/env python3
"""The one command a subagent uses in a test run."""

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

SERVICE_URL: str = "http://127.0.0.1:8766"
TIMEOUT_SECONDS: float = 180.0


def _request(
    path: str,
    body: dict | None,
) -> str:
    request = urllib.request.Request(  # noqa: S310 - fixed local service URL
        f"{SERVICE_URL}{path}",
        data=None if body is None else json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:  # nosec B310 - fixed local service URL
            return json.loads(response.read().decode("utf-8"))["text"]
    except urllib.error.HTTPError as error:
        return f"Error: {error.read().decode('utf-8', 'replace')}"


def _show(
    run: str,
    text: str,
) -> None:
    """Save the whole reply, note its length and file, then print it."""
    path = Path(__file__).resolve().parent / run / f"reply-{time.time_ns()}.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(text, encoding="utf-8")
    # On stderr, so the note survives "| head" and does not break "| python".
    print(f"[whole reply: {len(text)} characters, in {path.as_posix()}]", file=sys.stderr)
    sys.stderr.flush()
    print(text)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", required=True, help="The run id you were given")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("start", help="Print your instructions and the request")
    commands.add_parser("tools", help="List the tools you were given")
    commands.add_parser("finish", help="End the run")
    commands.add_parser("search", help="Search for tools").add_argument("text", metavar="query")
    call = commands.add_parser("call", help="Call a tool")
    call.add_argument("tool")
    call.add_argument("arguments", nargs="?", default="{}", help="JSON object, or - for stdin")
    return parser.parse_args()


def main() -> int:
    """Send one command to the service and print its reply."""
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stdin.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    args = _parse_args()
    path = f"/runs/{args.run}/{args.command}"
    if args.command in ("start", "tools"):
        print(_request(path, None))
        return 0
    if args.command == "finish":
        print(_request(path, {}))
        return 0
    if args.command == "search":
        _show(args.run, _request(path, {"text": args.text}))
        return 0
    raw = sys.stdin.read() if args.arguments == "-" else args.arguments
    try:
        arguments = json.loads(raw)
    except json.JSONDecodeError as error:
        print(f"Error: the arguments are not a JSON object: {error}")
        return 1
    _show(args.run, _request(path, {"tool": args.tool, "arguments": arguments}))
    return 0


if __name__ == "__main__":
    sys.exit(main())

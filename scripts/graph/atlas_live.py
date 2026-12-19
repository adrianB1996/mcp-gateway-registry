#!/usr/bin/env python3
"""Run the MCP-Atlas agent test against live keyless tools in MCP-Atlas's sandbox.

Plan: "Agent test 3: live keyless tools from MCP-Atlas's own sandbox". The agent,
search arms and records are those of ``atlas_agent.py``; only tool calls differ.
Calls to tools the sandbox runs go to its ``/call-tool`` endpoint. Any other tool
answers that it is unavailable, and is refused until a later search returns it.

Usage:
    uv run python scripts/graph/atlas_live.py --arm handed --arm memory-tool-level \\
        --arm memory-graph --model qwen3.6:35b \\
        --tasks-file .scratchpad/graph/atlas/agent/live-tasks-final.json \\
        --sandbox-env PATH_TO_ENV_FILE --output .scratchpad/graph/atlas/agent/live.jsonl
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path

import httpx

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph import atlas_agent as agent  # noqa: E402

logger = logging.getLogger(__name__)

DEFAULT_SANDBOX_URL: str = "http://127.0.0.1:1984"
SANDBOX_TIMEOUT_SECONDS: float = 180.0
PROMPT_VERSION: str = "v3-live"
UNAVAILABLE: str = "This tool is unavailable for this request. Use a different tool."
REFUSED: str = (
    "This tool already replied that it is unavailable, and no newer search returned it. "
    "Search for another kind of tool or use a different tool."
)
# Frozen in the plan before any live run.
SYSTEM_SEARCH_V3: str = agent.SYSTEM_SEARCH_V2 + (
    " A tool that replies that it is unavailable cannot be used for this request: choose "
    "a different tool from your search results, or search for another kind of tool."
)


def _read_token(env_file: Path) -> str:
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith("SANDBOX_AUTH_TOKEN="):
            return line.split("=", 1)[1].strip()
    raise ValueError(f"No SANDBOX_AUTH_TOKEN in {env_file}")


def _content_text(blocks: list[dict]) -> str:
    return "\n".join(str(block.get("text", "")) for block in blocks if isinstance(block, dict))


class LiveTools:
    """Answers one task's tool calls from the live sandbox."""

    def __init__(
        self,
        client: httpx.Client,
        sandbox_url: str,
        running: set[str],
        live_names: dict[str, str],
    ) -> None:
        self._client = client
        self._url = sandbox_url.rstrip("/")
        self._running = running
        self._live_names = live_names
        self.failed: set[str] = set()
        self.counts = {"live": 0, "errors": 0, "unavailable": 0, "refused": 0}

    def shown(
        self,
        tool_ids: list[str],
    ) -> None:
        """A search returned these tools, so they may be tried again."""
        self.failed -= set(tool_ids)

    def call(
        self,
        tool_id: str,
        arguments: dict,
    ) -> str:
        """Call the tool live, or say it is unavailable."""
        if tool_id in self.failed:
            self.counts["refused"] += 1
            return REFUSED
        name = self._live_names.get(tool_id, "")
        if name not in self._running:
            self.failed.add(tool_id)
            self.counts["unavailable"] += 1
            return UNAVAILABLE
        self.counts["live"] += 1
        body = {"tool_name": name, "tool_args": arguments, "use_cache": True}
        try:
            response = self._client.post(f"{self._url}/call-tool", json=body)
        except httpx.HTTPError as error:
            self.counts["errors"] += 1
            return f"Error: {error}"
        if response.status_code != 200:
            self.counts["errors"] += 1
            return f"Error: {response.json().get('detail', response.text)}"
        return _content_text(response.json())


def _running_tools(
    client: httpx.Client,
    sandbox_url: str,
) -> set[str]:
    response = client.post(f"{sandbox_url.rstrip('/')}/list-tools")
    response.raise_for_status()
    return {tool["name"] for tool in response.json()}


def _live_tasks(tasks_file: Path) -> list[dict]:
    wanted = set(json.loads(tasks_file.read_text(encoding="utf-8"))["live_tasks"])
    return [task for task in agent._load_tasks(0) if task["id"] in wanted]


def _hook_search(
    backend: agent.SearchBackend | None,
    tools: LiveTools,
) -> None:
    if backend is None:
        return
    base = type(backend).search

    def search(query: str) -> list[dict]:
        found = base(backend, query)
        tools.shown([entry["tool"] for entry in found])
        return found

    backend.search = search  # type: ignore[method-assign]


def _run_one(
    arm: str,
    task: dict,
    backends: dict[str, agent.SearchBackend | None],
    chat: agent.OllamaChat,
    live: LiveTools,
    snapshot: tuple[dict[str, dict], dict[str, str]],
) -> dict:
    tools, atlas_ids = snapshot
    backend = backends[arm]
    _hook_search(backend, live)
    if backend is None:
        spec = agent._handed_specs(task["enabled"], atlas_ids, tools)
        system = agent.SYSTEM_HANDED
    else:
        backend.task_id = task["id"]
        spec, system = agent.SEARCH_TOOLS_SPEC, SYSTEM_SEARCH_V3
    record = agent._run_task(chat, task["prompt"], spec, system, live, backend, atlas_ids)
    base = {"task": task["id"], "arm": arm, "model": chat.model, "run": 1}
    return {**base, "prompt_version": PROMPT_VERSION, **live.counts, **record}


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the MCP-Atlas agent test against live keyless tools",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--arm", choices=agent.ARMS, action="append", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tasks-file", type=Path, required=True)
    parser.add_argument("--sandbox-env", type=Path, required=True, help="File with the token")
    parser.add_argument("--sandbox-url", default=DEFAULT_SANDBOX_URL)
    parser.add_argument(
        "--memory-run", type=Path, default=agent.ATLAS_DIR / "run-tool-level-memory.json"
    )
    parser.add_argument("--ollama-url", default=agent.DEFAULT_OLLAMA_URL)
    parser.add_argument("--registry-url", default="http://localhost")
    parser.add_argument(
        "--client-credentials",
        type=Path,
        default=_REPO_ROOT.parent / "brain-eval" / ".oauth-tokens" / "admin-bot.json",
    )
    parser.add_argument("--id-map", type=Path, default=agent.ATLAS_DIR / "registry-ids.json")
    return parser.parse_args()


def main() -> int:
    """Run every live task for each arm, interleaved task by task, appending results."""
    args = _parse_args()
    snapshot = agent._snapshot_tools()
    live_names = {tool_id: name for name, tool_id in snapshot[1].items()}
    tasks = _live_tasks(args.tasks_file)
    backends = {arm: agent._backend(arm, args, snapshot[0]) for arm in args.arm}
    chat = agent.OllamaChat(args.model, args.ollama_url)
    done = agent._done_keys(args.output)
    headers = {"Authorization": f"Bearer {_read_token(args.sandbox_env)}"}
    start = time.time()
    with httpx.Client(headers=headers, timeout=SANDBOX_TIMEOUT_SECONDS) as client:
        running = _running_tools(client, args.sandbox_url)
        logger.info(f"{len(running)} live tools; {len(tasks)} tasks; arms {args.arm}")
        for index, task in enumerate(tasks, start=1):
            for arm in args.arm:
                if (task["id"], arm, args.model, 1) in done:
                    continue
                live = LiveTools(client, args.sandbox_url, running, live_names)
                try:
                    row = _run_one(arm, task, backends, chat, live, snapshot)
                except httpx.HTTPStatusError as error:
                    logger.error(f"[{index}/{len(tasks)}] {arm} stopped, not recorded: {error}")
                    continue
                with args.output.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row) + "\n")
                logger.info(f"[{index}/{len(tasks)}] {arm}: {row['steps']} steps, {live.counts}")
    logger.info(f"Finished in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

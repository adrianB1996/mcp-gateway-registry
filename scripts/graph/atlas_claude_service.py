#!/usr/bin/env python3
"""Serve MCP-Atlas tools and searches to Claude Code subagents, and record every run.

Plan: "Agent test 4: Claude subagents on live keyless tools". The searches, memory,
live tools and records are those of agent test 3 (``atlas_live.py``); only the agent
differs. A subagent reaches this service through ``atlas_agent_cli.py``, with the run
id the orchestrator gives it. The orchestrator opens each run with a key that only it
holds, so a subagent cannot choose its task or setup.

Usage:
    uv run python scripts/graph/atlas_claude_service.py \\
        --tasks-file .scratchpad/graph/atlas/agent/live-tasks-final.json \\
        --sandbox-env PATH_TO_ENV_FILE --key-file PATH_TO_KEY_FILE \\
        --output .scratchpad/graph/atlas/agent/claude.jsonl
"""

import argparse
import json
import logging
import secrets
import sys
import time
from dataclasses import (
    dataclass,
    field,
)
from pathlib import Path

import httpx
import uvicorn
from fastapi import (
    FastAPI,
    Header,
    HTTPException,
)
from pydantic import BaseModel

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph import atlas_agent as agent  # noqa: E402
from graph import atlas_live as live_mod  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 8765
PROMPT_VERSION: str = "claude-v1"
STEP_LIMIT_REPLY: str = (
    "Step limit reached: no more searches or tool calls. Submit your final answer now "
    "with the answer command."
)


class RunRequest(BaseModel):
    """The orchestrator opens one run."""

    task: str
    arm: str
    model: str


class SearchRequest(BaseModel):
    """A subagent's search."""

    query: str


class CallRequest(BaseModel):
    """A subagent's tool call."""

    tool: str
    arguments: dict = {}


class AnswerRequest(BaseModel):
    """A subagent's final answer."""

    answer: str


@dataclass
class Run:
    """One task in one setup, as one subagent works on it."""

    task: dict
    arm: str
    model: str
    live: live_mod.LiveTools
    start: float = field(default_factory=time.time)
    record: dict = field(default_factory=lambda: {"calls": [], "searches": [], "steps": 0})
    closed: bool = False


@dataclass
class State:
    """Everything loaded once at start-up."""

    args: argparse.Namespace
    key: str
    tasks: dict[str, dict]
    tools: dict[str, dict]
    atlas_ids: dict[str, str]
    live_names: dict[str, str]
    backends: dict[str, agent.SearchBackend | None]
    client: httpx.Client
    running: set[str]
    runs: dict[str, Run] = field(default_factory=dict)


def _load_state(args: argparse.Namespace) -> State:
    tools, atlas_ids = agent._snapshot_tools()
    live_names = {tool_id: name for name, tool_id in atlas_ids.items()}
    tasks = {task["id"]: task for task in live_mod._live_tasks(args.tasks_file)}
    logger.info(f"{len(tasks)} live tasks; building the three setups (graph search is slow)")
    backends = {arm: agent._backend(arm, args, tools) for arm in agent.ARMS}
    headers = {"Authorization": f"Bearer {live_mod._read_token(args.sandbox_env)}"}
    client = httpx.Client(headers=headers, timeout=live_mod.SANDBOX_TIMEOUT_SECONDS)
    running = live_mod._running_tools(client, args.sandbox_url)
    key = args.key_file.read_text(encoding="utf-8").strip()
    logger.info(f"{len(running)} live tools; ready")
    return State(args, key, tasks, tools, atlas_ids, live_names, backends, client, running)


def _open_run(
    state: State,
    request: RunRequest,
) -> str:
    if request.task not in state.tasks or request.arm not in agent.ARMS:
        raise HTTPException(status_code=400, detail="Unknown task or setup")
    live = live_mod.LiveTools(state.client, state.args.sandbox_url, state.running, state.live_names)
    run_id = secrets.token_hex(4)
    state.runs[run_id] = Run(state.tasks[request.task], request.arm, request.model, live)
    logger.info(f"Opened run {run_id}: task {request.task}, setup {request.arm}")
    return run_id


def _get_run(
    state: State,
    run_id: str,
) -> Run:
    run = state.runs.get(run_id)
    if run is None or run.closed:
        raise HTTPException(status_code=404, detail="Unknown or finished run id")
    return run


def _step(run: Run) -> bool:
    """Count one search or call; False once the step limit is used up."""
    if run.record["steps"] >= agent.MAX_STEPS:
        run.record["stopped"] = "step limit"
        return False
    run.record["steps"] += 1
    return True


def _search(
    state: State,
    run: Run,
    query: str,
) -> str:
    backend = state.backends[run.arm]
    if backend is None:
        return "Search is not available: use the tools command to see your tools."
    if not _step(run):
        return STEP_LIMIT_REPLY
    run.record["searches"].append(query)
    backend.task_id = run.task["id"]
    found = backend.search(query)
    run.live.shown([entry["tool"] for entry in found])
    return json.dumps(found, indent=1)


def _call(
    state: State,
    run: Run,
    request: CallRequest,
) -> str:
    if not _step(run):
        return STEP_LIMIT_REPLY
    name = request.tool.strip()
    tool_id = state.atlas_ids.get(name, name) if state.backends[run.arm] is None else name
    run.record["calls"].append(tool_id)
    return run.live.call(tool_id, request.arguments)[: agent.MAX_OUTPUT_CHARS]


def _handed_tools(
    state: State,
    run: Run,
) -> str:
    if state.backends[run.arm] is not None:
        return "No tool list for this request: use the search command to find tools."
    specs = agent._handed_specs(run.task["enabled"], state.atlas_ids, state.tools)
    return json.dumps([spec["function"] for spec in specs], indent=1)


def _close_run(
    state: State,
    run_id: str,
    run: Run,
    answer: str,
) -> None:
    run.closed = True
    run.record["answer"] = answer
    run.record["seconds"] = round(time.time() - run.start, 1)
    row = {
        "task": run.task["id"],
        "arm": run.arm,
        "model": run.model,
        "run": 1,
        "run_id": run_id,
        "prompt_version": PROMPT_VERSION,
        **run.live.counts,
        **run.record,
    }
    with state.args.output.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
    logger.info(f"Closed run {run_id}: {run.record['steps']} steps, {run.live.counts}")


def _build_app(state: State) -> FastAPI:
    app = FastAPI()

    @app.post("/runs")
    def open_run(request: RunRequest, x_orchestrator_key: str = Header("")) -> dict:
        if not secrets.compare_digest(x_orchestrator_key, state.key):
            raise HTTPException(status_code=403, detail="Only the orchestrator opens runs")
        return {"run": _open_run(state, request)}

    @app.get("/runs/{run_id}/tools")
    def tools(run_id: str) -> dict:
        return {"text": _handed_tools(state, _get_run(state, run_id))}

    @app.post("/runs/{run_id}/search")
    def search(run_id: str, request: SearchRequest) -> dict:
        return {"text": _search(state, _get_run(state, run_id), request.query)}

    @app.post("/runs/{run_id}/call")
    def call(run_id: str, request: CallRequest) -> dict:
        return {"text": _call(state, _get_run(state, run_id), request)}

    @app.post("/runs/{run_id}/answer")
    def answer(run_id: str, request: AnswerRequest) -> dict:
        _close_run(state, run_id, _get_run(state, run_id), request.answer)
        return {"text": "Answer recorded."}

    return app


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Serve MCP-Atlas searches and live tools to Claude subagents",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--tasks-file", type=Path, required=True)
    parser.add_argument("--sandbox-env", type=Path, required=True, help="File with the token")
    parser.add_argument("--key-file", type=Path, required=True, help="Orchestrator key file")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--sandbox-url", default=live_mod.DEFAULT_SANDBOX_URL)
    parser.add_argument(
        "--memory-run", type=Path, default=agent.ATLAS_DIR / "run-tool-level-memory.json"
    )
    parser.add_argument("--registry-url", default="http://localhost")
    parser.add_argument(
        "--client-credentials",
        type=Path,
        default=_REPO_ROOT.parent / "brain-eval" / ".oauth-tokens" / "admin-bot.json",
    )
    parser.add_argument("--id-map", type=Path, default=agent.ATLAS_DIR / "registry-ids.json")
    return parser.parse_args()


def main() -> int:
    """Load the setups once, then serve runs until stopped."""
    args = _parse_args()
    start = time.time()
    state = _load_state(args)
    logger.info(f"Loaded in {time.time() - start:.0f} s; serving on {HOST}:{args.port}")
    uvicorn.run(_build_app(state), host=HOST, port=args.port, log_level="warning")
    return 0


if __name__ == "__main__":
    sys.exit(main())

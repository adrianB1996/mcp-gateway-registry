#!/usr/bin/env python3
"""Serve registry search and AppWorld's apps to Claude subagents, and score every run.

Plan: ``eval_docs/kg-ontology-search/appworld-plan.md``. A subagent reaches this service
through ``appworld_cli.py`` with a run id. Only the orchestrator can open a run, so a
subagent cannot choose its task or setup, and it is never told whether it passed.

Each run gets its own AppWorld world: world N is an API server on port 9000+N and an
environment server on port 9200+N. The output holds AppWorld data, so it belongs in the
git-ignored scratchpad.

Usage:
    uv run python scripts/graph/appworld_service.py --key-file PATH --worlds 5 \\
        --work-dir PATH --output .scratchpad/appworld/runs/pilot.jsonl
"""

import argparse
import json
import logging
import re
import secrets
import sys
import threading
import time
from dataclasses import (
    dataclass,
    field,
)
from pathlib import Path
from typing import Any

import httpx
import uvicorn
from fastapi import (
    FastAPI,
    Header,
    HTTPException,
)
from pydantic import BaseModel

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.appworld_bridge import (  # noqa: E402
    _response_payload,
    build_request,
    load_apps,
)
from graph.appworld_load import registry_client  # noqa: E402
from graph.appworld_run import (  # noqa: E402
    DEFAULT_DATA_DIR,
    SAVE_CODE,
    task_prompt,
)

logger = logging.getLogger(__name__)

HOST: str = "127.0.0.1"
PORT: int = 8766
APIS_PORT: int = 9000
ENV_PORT: int = 9200
SETUPS: tuple[str, ...] = ("search", "reference")
MAX_STEPS: int = 600
MAX_TOOLS: int = 10
MAX_OUTPUT_CHARS: int = 20000
WORLD_TIMEOUT_SECONDS: float = 600.0
# Every task ends with this call, so the reference run gets it whether or not it is listed.
FINAL_TOOL: str = "aw-supervisor/complete_task"
STEP_LIMIT_REPLY: str = "Step limit reached. End the run now with the finish command."
CLI: str = "python {cli} --run {run}"
SEARCH_INTRO: str = (
    "The tools can be found by searching. Search returns tools with their arguments."
)
TOOLS_INTRO: str = "The tools command lists the tools you need, with their arguments."
INSTRUCTIONS: str = """You are an assistant that completes a person's request using the tools of their apps. You work only through these commands, run with Bash:

{first}
    {cli} call SERVER/TOOL '{{"argument": "value"}}'
    {cli} finish

{intro}

Rules:
- Use only these commands to get information or change anything. You may filter their output and run them in loops or short scripts, one call at a time. If you need files of your own, keep them in {folder}. Do not read, list or search any other files on this machine, and do not use the web.
- This is a test system. The person and their apps are made up, you have your own private copy, and nothing you do reaches a real person. The request is approved, so carry out every step of it.
- Nobody can answer questions while you work. Complete the request yourself, and change nothing it does not ask for.
- You have at most {steps} searches and tool calls in all.
- When you are finished, run the finish command, then reply with only the word "done".

The request:
{request}"""


class RunRequest(BaseModel):
    """The orchestrator opens one run."""

    task: str
    setup: str
    model: str


class SearchRequest(BaseModel):
    """A subagent's search."""

    text: str


class CallRequest(BaseModel):
    """A subagent's tool call."""

    tool: str
    arguments: dict = {}


@dataclass
class Run:
    """One task in one setup, as one subagent works on it."""

    id: str
    task: str
    setup: str
    model: str
    world: int
    prompt: str
    start: float = field(default_factory=time.time)
    shown: set[str] = field(default_factory=set)
    events: list[dict] = field(default_factory=list)
    # AppWorld's API server breaks on concurrent requests.
    lock: threading.Lock = field(default_factory=threading.Lock)


@dataclass
class State:
    """Everything loaded once at start-up."""

    key: str
    output: Path
    work_dir: Path
    data_dir: Path
    apps: dict[str, dict[str, Any]]
    registry: Any
    http: httpx.Client
    free_worlds: list[int]
    lock: threading.Lock = field(default_factory=threading.Lock)
    runs: dict[str, Run] = field(default_factory=dict)


def _env(
    state: State,
    world: int,
    action: str,
    body: dict[str, Any],
) -> Any:
    url = f"http://127.0.0.1:{ENV_PORT + world}/{action}"
    return state.http.post(url, json=body).raise_for_status().json()["output"]


def open_world(
    state: State,
    world: int,
    task: str,
    label: str,
) -> str:
    """Load a task's world and return the request text."""
    body = {
        "task_id": task,
        "experiment_name": label,
        "remote_apis_url": f"http://appworld-apis-{world}:9000",
    }
    return task_prompt(_env(state, world, "initialize", body))


def close_world(
    state: State,
    world: int,
    task: str,
) -> dict[str, Any]:
    """Save the end state, score it and free the world."""
    try:
        # The evaluator reads from disk, and only a code step writes to disk (finding 18).
        _env(state, world, "execute", {"task_id": task, "code": SAVE_CODE})
        return _env(state, world, "evaluate", {"task_id": task, "suppress_errors": True})
    finally:
        _env(state, world, "close", {"task_id": task})


def call_api(
    state: State,
    world: int,
    tool: str,
    arguments: dict[str, Any],
) -> tuple[str, bool]:
    """Call one app API in one world. Returns the reply and whether it is an error."""
    server, _, name = tool.partition("/")
    api = state.apps.get(server.removeprefix("aw-"), {}).get("apis", {}).get(name)
    if api is None or not server.startswith("aw-"):
        return "Error: this tool is not available to you. Trying again will not help.", True
    request = build_request(
        f"http://127.0.0.1:{APIS_PORT + world}", api["method"], api["path"], arguments
    )
    payload, is_error = _response_payload(state.http.request(**request))
    return json.dumps(payload, default=str), is_error


def required_tools(
    data_dir: Path,
    task: str,
) -> list[str]:
    """The tools AppWorld lists for a practice task, in the registry's names."""
    path = data_dir / "tasks" / task / "ground_truth" / "compiled_solution.py"
    # AppWorld's own definition: the APIs its reference solution names (ground_truth.py).
    named = set(re.findall(r"apis\.(\w+)\.(\w+)", path.read_text(encoding="utf-8")))
    tools = [f"aw-{app}/{api}" for app, api in sorted(named)]
    return tools if FINAL_TOOL in tools else [*tools, FINAL_TOOL]


def _instructions(
    state: State,
    run: Run,
) -> str:
    cli = CLI.format(cli=(_SCRIPTS_DIR / "graph" / "appworld_cli.py").as_posix(), run=run.id)
    reference = run.setup == "reference"
    folder = state.work_dir / run.id
    folder.mkdir(parents=True, exist_ok=True)
    first = f"    {cli} tools" if reference else f'    {cli} search "what you are looking for"'
    return INSTRUCTIONS.format(
        first=first,
        cli=cli,
        intro=TOOLS_INTRO if reference else SEARCH_INTRO,
        folder=folder.as_posix(),
        steps=MAX_STEPS,
        request=run.prompt,
    )


def _search(
    state: State,
    run: Run,
    query: str,
) -> str:
    with state.lock:
        found = state.registry.semantic_search(query, entity_types=["tool"], max_results=MAX_TOOLS)
    tools = [
        {
            "tool": f"{hit.server_path.strip('/')}/{hit.tool_name}",
            "description": hit.description,
            "arguments": hit.inputSchema,
        }
        for hit in found.tools[:MAX_TOOLS]
    ]
    run.shown |= {hit["tool"] for hit in tools}
    run.events[-1]["tools"] = [hit["tool"] for hit in tools]
    return json.dumps({"tools": tools})


def _tool_list(
    state: State,
    run: Run,
) -> str:
    tools = []
    for tool_id in required_tools(state.data_dir, run.task):
        app, _, name = tool_id.removeprefix("aw-").partition("/")
        tool = state.apps[app]["apis"][name]["tool"]
        tools.append(
            {"tool": tool_id, "description": tool.description, "arguments": tool.input_schema}
        )
    run.shown |= {tool["tool"] for tool in tools}
    return json.dumps({"tools": tools})


def _call(
    state: State,
    run: Run,
    request: CallRequest,
) -> str:
    event = run.events[-1]
    event |= {"arguments": request.arguments, "seen": request.tool in run.shown}
    with run.lock:
        text, is_error = call_api(state, run.world, request.tool, request.arguments)
    event |= {"error": is_error, "reply": text[:500]}
    return text[:MAX_OUTPUT_CHARS]


def _step(
    run: Run,
    kind: str,
    text: str,
) -> bool:
    """Record one search or call; False once the step limit is used up."""
    if len(run.events) >= MAX_STEPS:
        return False
    run.events.append({"kind": kind, "text": text})
    return True


def _finish(
    state: State,
    run: Run,
    finished: bool,
) -> None:
    """Score the world and write the run's record."""
    seconds = round(time.time() - run.start, 1)
    score = close_world(state, run.world, run.task)
    del state.runs[run.id]
    state.free_worlds.append(run.world)
    row = {
        "run": run.id,
        "task": run.task,
        "setup": run.setup,
        "model": run.model,
        "passed": bool(score.get("success")),
        "checks_passed": len(score.get("passes") or []),
        "failures": score.get("failures") or [],
        "checks": score.get("num_tests"),
        "finished": finished,
        "seconds": seconds,
        "events": run.events,
    }
    with state.output.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
    logger.info(f"Finished run {run.id} after {len(run.events)} steps")


def _get_run(
    state: State,
    run_id: str,
) -> Run:
    if run_id not in state.runs:
        raise HTTPException(status_code=404, detail="Unknown or finished run id")
    return state.runs[run_id]


def _open_run(
    state: State,
    request: RunRequest,
) -> dict[str, str]:
    if request.setup not in SETUPS:
        raise HTTPException(status_code=400, detail="Unknown setup")
    if not state.free_worlds:
        raise HTTPException(status_code=409, detail="Every world is in use")
    world = state.free_worlds.pop(0)
    run_id = secrets.token_hex(4)
    try:
        prompt = open_world(state, world, request.task, run_id)
    except httpx.HTTPError:
        state.free_worlds.append(world)
        raise
    state.runs[run_id] = Run(run_id, request.task, request.setup, request.model, world, prompt)
    return {"run": run_id}


def _add_orchestrator_routes(
    app: FastAPI,
    state: State,
) -> None:
    def _check(key: str) -> None:
        if not secrets.compare_digest(key, state.key):
            raise HTTPException(status_code=403, detail="Only the orchestrator may do this")

    @app.post("/runs")
    def open_run(request: RunRequest, x_orchestrator_key: str = Header("")) -> dict:
        _check(x_orchestrator_key)
        return _open_run(state, request)

    @app.post("/runs/{run_id}/end")
    def end_run(run_id: str, x_orchestrator_key: str = Header("")) -> dict:
        _check(x_orchestrator_key)
        _finish(state, _get_run(state, run_id), finished=False)
        return {"text": "Ended without the finish command."}


def _build_app(
    state: State,
) -> FastAPI:
    app = FastAPI()
    _add_orchestrator_routes(app, state)

    @app.get("/runs/{run_id}/start")
    def start(run_id: str) -> dict:
        run = _get_run(state, run_id)
        run.start = time.time()
        return {"text": _instructions(state, run)}

    @app.get("/runs/{run_id}/tools")
    def tools(run_id: str) -> dict:
        run = _get_run(state, run_id)
        if run.setup != "reference":
            return {"text": "No tool list for this request: use the search command."}
        return {"text": _tool_list(state, run)}

    @app.post("/runs/{run_id}/search")
    def search(run_id: str, request: SearchRequest) -> dict:
        run = _get_run(state, run_id)
        if run.setup == "reference":
            return {"text": "Search is not available: use the tools command."}
        ok = _step(run, "search", request.text)
        return {"text": _search(state, run, request.text) if ok else STEP_LIMIT_REPLY}

    @app.post("/runs/{run_id}/call")
    def call(run_id: str, request: CallRequest) -> dict:
        run = _get_run(state, run_id)
        ok = _step(run, "call", request.tool)
        return {"text": _call(state, run, request) if ok else STEP_LIMIT_REPLY}

    @app.post("/runs/{run_id}/finish")
    def finish(run_id: str) -> dict:
        _finish(state, _get_run(state, run_id), finished=True)
        return {"text": "Run ended."}

    return app


def main() -> None:
    """Load everything, then serve on this machine only."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
    )
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--work-dir", type=Path, required=True, help="Folders for the agents")
    parser.add_argument("--worlds", type=int, default=1)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    state = State(
        key=args.key_file.read_text(encoding="utf-8").strip(),
        output=args.output,
        work_dir=args.work_dir,
        data_dir=args.data_dir,
        apps=load_apps(args.data_dir / "api_docs"),
        registry=registry_client(),
        http=httpx.Client(timeout=WORLD_TIMEOUT_SECONDS),
        free_worlds=list(range(args.worlds)),
    )
    logger.info(f"Ready with {args.worlds} worlds")
    uvicorn.run(_build_app(state), host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Serve registry search and EnterpriseOps-Gym tools to Claude subagents, and record every run.

Plan: ``eval_docs/kg-ontology-search/context-graph-plan.md``. A subagent reaches this
service through ``gym_cli.py`` with a run id. Only the orchestrator can open a run, so a
subagent cannot choose its task or setup, and it is never told whether it passed.

Usage:
    uv run python scripts/graph/gym_service.py --key-file PATH --output PATH.jsonl
"""

import argparse
import json
import logging
import secrets
import sys
import threading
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
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.gym_build import GYM_DIR  # noqa: E402
from graph.gym_load import registry_client  # noqa: E402

logger = logging.getLogger(__name__)

HOST: str = "127.0.0.1"
PORT: int = 8766
WORKER_URL: str = "http://127.0.0.1:8770"
SETUPS: tuple[str, ...] = ("search", "skills", "reference")
MAX_STEPS: int = 50
MAX_TOOLS: int = 10
MAX_SKILLS: int = 5
MAX_OUTPUT_CHARS: int = 20000
STEP_LIMIT_REPLY: str = "Step limit reached. Submit your final answer now with the answer command."
CLI: str = "python {cli} --run {run}"
SEARCH_COMMANDS: str = f"""    {CLI} search "what you are looking for"
    {CLI} skill SKILL_NAME
    {CLI} call SERVER/TOOL '{{{{"argument": "value"}}}}'
    {CLI} answer "your final answer"
"""
REFERENCE_COMMANDS: str = f"""    {CLI} tools
    {CLI} call SERVER/TOOL '{{{{"argument": "value"}}}}'
    {CLI} answer "your final answer"
"""
SEARCH_INTRO: str = (
    "The company's tools and its procedures (skills) can be found by searching its registry. "
    "Search returns tools with their arguments, and any matching skills, which the skill "
    "command opens in full."
)
REFERENCE_INTRO: str = (
    "The tools command lists the tools you need. Follow the company policy at the end."
)
INSTRUCTIONS: str = """You are an assistant that completes requests from a company's staff in the company's own systems. You work only through these commands, run with Bash:

{commands}
{intro}

Rules:
- Use only these commands to get information or change anything. You may filter their output with standard command line tools. Do not read, list or search files on this machine, and do not use the web.
- This is a test system. The company, its people and its records are made up, you have your own private copy, and nothing you do or send reaches a real person. The request is approved, so carry out every step of it.
- Nobody can answer questions while you work. Complete the request yourself, and do only what the request and the company's rules call for.
- You have at most {steps} searches, skill reads and tool calls in all.
- When you are finished, submit a short final answer with the answer command, then reply with only the word "done".
{today}
The request:
{request}
{policy}"""


class RunRequest(BaseModel):
    """The orchestrator opens one run."""

    task: str
    setup: str
    model: str


class TextRequest(BaseModel):
    """A search, a skill name or a final answer."""

    text: str


class CallRequest(BaseModel):
    """A subagent's tool call."""

    tool: str
    arguments: dict = {}


@dataclass
class Run:
    """One task in one setup, as one subagent works on it."""

    id: str
    task: dict
    setup: str
    model: str
    database: str
    start: float = field(default_factory=time.time)
    shown: set[str] = field(default_factory=set)
    events: list[dict] = field(default_factory=list)


@dataclass
class State:
    """Everything loaded once at start-up."""

    key: str
    output: Path
    tasks: dict[str, dict]
    tools: dict[str, dict]
    registry: object
    worker: httpx.Client
    lock: threading.Lock = field(default_factory=threading.Lock)
    runs: dict[str, Run] = field(default_factory=dict)


def _load_state(args: argparse.Namespace) -> State:
    tasks = json.loads((GYM_DIR / "tasks" / "tasks.json").read_text(encoding="utf-8"))
    corpus = json.loads((GYM_DIR / "corpus.json").read_text(encoding="utf-8"))
    tools = {t["id"]: t for s in corpus["servers"] if s["name"][:4] == "gym-" for t in s["tools"]}
    return State(
        key=args.key_file.read_text(encoding="utf-8").strip(),
        output=args.output,
        tasks={task["task_id"]: task for task in tasks},
        tools=tools,
        registry=registry_client(),
        worker=httpx.Client(base_url=WORKER_URL, timeout=120),
    )


def _instructions(run: Run) -> str:
    """The subagent's whole brief. It is the same for every setup that searches."""
    reference = run.setup == "reference"
    policy = run.task["system_prompt"]
    today = [line.strip() for line in policy.splitlines() if "today's date" in line.lower()]
    commands = REFERENCE_COMMANDS if reference else SEARCH_COMMANDS
    return INSTRUCTIONS.format(
        commands=commands.format(cli=_SCRIPTS_DIR.as_posix() + "/graph/gym_cli.py", run=run.id),
        intro=REFERENCE_INTRO if reference else SEARCH_INTRO,
        steps=MAX_STEPS,
        today="".join(f"- {line}\n" for line in today),
        request=run.task["user_prompt"],
        policy=f"\nThe company policy:\n{policy}\n" if reference else "",
    )


def _search(state: State, run: Run, query: str) -> str:
    kinds = ["tool", "skill"] if run.setup == "skills" else ["tool"]
    with state.lock:
        found = state.registry.semantic_search(query, entity_types=kinds, max_results=MAX_TOOLS)
    tools = [
        {
            "tool": f"{hit.server_path.strip('/')}/{hit.tool_name}",
            "description": hit.description,
            "arguments": hit.inputSchema,
        }
        for hit in found.tools[:MAX_TOOLS]
    ]
    skills = [
        {"skill": hit.skill_name, "description": hit.description}
        for hit in found.skills[:MAX_SKILLS]
        if run.setup == "skills"
    ]
    run.shown |= {hit["tool"] for hit in tools}
    run.events[-1] |= {
        "tools": [hit["tool"] for hit in tools],
        "skills": [hit["skill"] for hit in skills],
    }
    return json.dumps({"skills": skills, "tools": tools} if skills else {"tools": tools})


def _read_skill(state: State, run: Run, name: str) -> str:
    if run.setup != "skills":
        return "Error: no skill with that name."
    try:
        with state.lock:
            return state.registry.get_skill_content(name).content
    except Exception as error:  # an unknown name is the agent's mistake, so tell it
        logger.warning(f"Skill {name} could not be read: {error}")
        return "Error: no skill with that name."


def _call(state: State, run: Run, request: CallRequest) -> str:
    run.events[-1] |= {"arguments": request.arguments, "seen": request.tool in run.shown}
    server, _, tool = request.tool.partition("/")
    if server != f"gym-{run.task['domain']}":
        run.events[-1]["error"] = True
        return "Error: you do not have access to this system. Trying again will not help."
    body = {"tool": tool, "arguments": request.arguments}
    reply = state.worker.post(f"/call/{run.database}", json=body).json()
    run.events[-1] |= {"error": reply["error"], "reply": reply["text"][:500]}
    return reply["text"][:MAX_OUTPUT_CHARS]


def _step(run: Run, kind: str, text: str) -> bool:
    """Record one search, skill read or call; False once the step limit is used up."""
    if len(run.events) >= MAX_STEPS:
        return False
    run.events.append({"kind": kind, "text": text})
    return True


def _finish(state: State, run: Run, answer: str | None) -> None:
    """Score the final database and write the run's record."""
    del state.runs[run.id]
    checks = state.worker.post(f"/close/{run.database}").json()["checks"]
    row = {
        "run": run.id,
        "task": run.task["task_id"],
        "domain": run.task["domain"],
        "setup": run.setup,
        "model": run.model,
        "passed": all(check["passed"] for check in checks),
        "checks": checks,
        "answer": answer,
        "seconds": round(time.time() - run.start, 1),
        "events": run.events,
    }
    with state.output.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(row) + "\n")
    logger.info(f"Finished run {run.id} after {len(run.events)} steps")


def _get_run(state: State, run_id: str) -> Run:
    if run_id not in state.runs:
        raise HTTPException(status_code=404, detail="Unknown or finished run id")
    return state.runs[run_id]


def _add_orchestrator_routes(app: FastAPI, state: State) -> None:
    def check(key: str) -> None:
        if not secrets.compare_digest(key, state.key):
            raise HTTPException(status_code=403, detail="Only the orchestrator may do this")

    @app.post("/runs")
    def open_run(request: RunRequest, x_orchestrator_key: str = Header("")) -> dict:
        check(x_orchestrator_key)
        if request.setup not in SETUPS or request.task not in state.tasks:
            raise HTTPException(status_code=400, detail="Unknown task or setup")
        reply = state.worker.post(f"/open/{request.task}").raise_for_status().json()
        run = Run(
            id=secrets.token_hex(4),
            task=state.tasks[request.task],
            setup=request.setup,
            model=request.model,
            database=reply["database"],
        )
        state.runs[run.id] = run
        return {"run": run.id}

    @app.post("/runs/{run_id}/end")
    def end_run(run_id: str, x_orchestrator_key: str = Header("")) -> dict:
        check(x_orchestrator_key)
        _finish(state, _get_run(state, run_id), None)
        return {"text": "Ended without an answer."}


def _build_app(state: State) -> FastAPI:
    app = FastAPI()
    _add_orchestrator_routes(app, state)

    @app.get("/runs/{run_id}/start")
    def start(run_id: str) -> dict:
        run = _get_run(state, run_id)
        run.start = time.time()
        return {"text": _instructions(run)}

    @app.get("/runs/{run_id}/tools")
    def tools(run_id: str) -> dict:
        run = _get_run(state, run_id)
        if run.setup != "reference":
            return {"text": "No tool list for this request: use the search command."}
        ids = [f"gym-{run.task['domain']}/{name}" for name in run.task["selected_tools"]]
        run.shown |= set(ids)
        keep = ("description", "input_schema")
        return {
            "text": json.dumps([{"tool": i} | {k: state.tools[i][k] for k in keep} for i in ids])
        }

    @app.post("/runs/{run_id}/search")
    def search(run_id: str, request: TextRequest) -> dict:
        run = _get_run(state, run_id)
        if run.setup == "reference":
            return {"text": "Search is not available: use the tools command."}
        ok = _step(run, "search", request.text)
        return {"text": _search(state, run, request.text) if ok else STEP_LIMIT_REPLY}

    @app.post("/runs/{run_id}/skill")
    def skill(run_id: str, request: TextRequest) -> dict:
        run = _get_run(state, run_id)
        ok = _step(run, "skill", request.text)
        return {"text": _read_skill(state, run, request.text) if ok else STEP_LIMIT_REPLY}

    @app.post("/runs/{run_id}/call")
    def call(run_id: str, request: CallRequest) -> dict:
        run = _get_run(state, run_id)
        ok = _step(run, "call", request.tool)
        return {"text": _call(state, run, request) if ok else STEP_LIMIT_REPLY}

    @app.post("/runs/{run_id}/answer")
    def answer(run_id: str, request: TextRequest) -> dict:
        _finish(state, _get_run(state, run_id), request.text)
        return {"text": "Answer recorded."}

    return app


def main() -> None:
    """Load everything, then serve on this machine only."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    state = _load_state(parser.parse_args())
    logger.info("Ready")
    uvicorn.run(_build_app(state), host=HOST, port=PORT, log_level="warning")


if __name__ == "__main__":
    main()

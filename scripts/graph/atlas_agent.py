#!/usr/bin/env python3
"""Run a local agent on MCP-Atlas test tasks, answering tool calls from recorded outputs.

Each test task's trajectory records every tool output, and MCP-Atlas's claims are
written from those outputs. A call to a tool the trajectory used gets the recorded
output whose arguments share the most key-value pairs with the call's (ties: the
earliest not yet returned); any other call gets a fixed "no results" reply. Nothing
runs server code and nothing leaves the machine.

Arms (plan: "Agent test on MCP-Atlas"):
- ``handed``: no search; the task's enabled tools are given as functions.
- ``memory-tool-level``: shared memory over the registry's tool-level search.
- ``memory-graph``: shared memory over graph search without skills.

Results are appended as JSON lines, one per task run; a rerun skips finished runs.

Usage:
    uv run python scripts/graph/atlas_agent.py --arm handed --model gemma4:12b \\
        --pilot 50 --output .scratchpad/graph/atlas/agent/pilot.jsonl
"""

import argparse
import hashlib
import json
import logging
import sys
import time
from collections.abc import Callable
from pathlib import Path

import httpx
import polars as pl

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.atlas_memory import with_memory  # noqa: E402
from graph.atlas_search import (  # noqa: E402
    ATLAS_DIR,
    MAX_QUERY_CHARS,
    GraphRunner,
    _registry_runner,
    usage_links,
)
from graph.graph_search import GraphSearch  # noqa: E402
from graph.load_graph import _merge_synonyms  # noqa: E402
from graph.run_gate import (  # noqa: E402
    DEFAULT_MINILM_PATH,
    MINILM_CACHE_FILE,
    _minilm_embedder,
)
from graph.snapshot import load_snapshot  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

ARMS: tuple[str, ...] = ("handed", "memory-tool-level", "memory-graph")
MAX_STEPS: int = 30
MAX_OUTPUT_CHARS: int = 6000
MAX_DESCRIPTION_CHARS: int = 300
NUM_CTX: int = 16384
NUM_BATCH: int = 512
SEED: int = 0
TEMPERATURE: float = 0.0
REQUEST_TIMEOUT_SECONDS: float = 600.0
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
NO_RESULTS: str = "No results for this request."
ATLAS_PARQUET: Path = _REPO_ROOT / ".scratchpad/graph/data/mcp-atlas/MCP-Atlas.parquet"
SNAPSHOT: Path = _REPO_ROOT / ".scratchpad/graph/snapshot-real.json"
EXTRACTION: Path = _REPO_ROOT / ".scratchpad/graph/extraction-real-gemma4-12b-v4.json"

# Written once before the pilot; never changed for results.
SYSTEM_SEARCH: str = (
    "You complete the user's request by using tools. You do not know the tools in "
    "advance: call search_tools with a short description of what you need, then call "
    "a tool from the results with call_tool, giving its exact tool id and its "
    "arguments. Search again whenever you need another kind of tool. Base your answer "
    "on the tool results. When you have everything, reply with the final answer as "
    "plain text, without calling a tool."
)
# Agent test 2: frozen in the plan before any run; written from the pilot's failure
# kinds without naming any MCP-Atlas tool, server or task.
SYSTEM_SEARCH_V2: str = (
    "You complete the user's request by using tools. The tools can reach the user's "
    "own files, databases, repositories and accounts as well as public data, so never "
    "say you lack access before you have searched for a tool. You do not know the tools "
    "in advance. search_tools finds tools, not answers: describe the kind of action a "
    "tool should perform, what it does and on what, not the fact you want. Each result "
    "gives a tool id; to use a tool, call call_tool with that exact id and its "
    "arguments. Prefer calling a tool you have already found over searching again, and "
    "never repeat a search you have already made. Requests often need several tools in "
    "turn: use each result to decide the next step. Base your answer on the tool "
    "results. When you have everything, reply with the final answer as plain text, "
    "without calling a tool."
)
SEARCH_PROMPTS: dict[str, str] = {"v1": SYSTEM_SEARCH, "v2": SYSTEM_SEARCH_V2}
SYSTEM_HANDED: str = (
    "You complete the user's request by using the tools you are given. Base your "
    "answer on the tool results. When you have everything, reply with the final "
    "answer as plain text, without calling a tool."
)
SEARCH_TOOLS_SPEC: list[dict] = [
    {
        "type": "function",
        "function": {
            "name": "search_tools",
            "description": "Find tools for a task. Returns up to 10 tools with their ids.",
            "parameters": {
                "type": "object",
                "properties": {"query": {"type": "string", "description": "What you need"}},
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "call_tool",
            "description": "Call a tool found by search_tools.",
            "parameters": {
                "type": "object",
                "properties": {
                    "tool": {"type": "string", "description": "The tool id from search"},
                    "arguments": {"type": "object", "description": "The tool's arguments"},
                },
                "required": ["tool", "arguments"],
            },
        },
    },
]


def _norm(value: object) -> str:
    return (
        json.dumps(value, sort_keys=True).lower()
        if not isinstance(value, str)
        else value.strip().lower()
    )


def _as_dict(value: object) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, str):
        try:
            parsed = json.loads(value)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def _output_text(content: object) -> str:
    if isinstance(content, list):
        return "\n".join(str(part.get("text", "")) for part in content if isinstance(part, dict))
    return str(content)


class Replayer:
    """Answers one task's tool calls from its recorded trajectory."""

    def __init__(
        self,
        trajectory: list[dict],
        atlas_ids: dict[str, str],
    ) -> None:
        self.recorded: dict[str, list[tuple[dict, str]]] = {}
        outputs = {s.get("tool_call_id"): s for s in trajectory if s.get("role") == "tool"}
        ordered = [s for s in trajectory if s.get("role") == "tool"]
        position = 0
        for step in trajectory:
            for call in step.get("tool_calls") or []:
                found = outputs.get(call.get("id"))
                if found is None and position < len(ordered):
                    found = ordered[position]
                position += 1
                tool_id = atlas_ids.get(call["function"]["name"], call["function"]["name"])
                args = _as_dict(call["function"].get("arguments"))
                text = _output_text(found.get("content")) if found else NO_RESULTS
                self.recorded.setdefault(tool_id, []).append((args, text))
        self._returned: set[tuple[str, int]] = set()

    def call(
        self,
        tool_id: str,
        arguments: dict,
    ) -> str:
        """Return the recorded output that best matches the call, or the fixed reply."""
        options = self.recorded.get(tool_id)
        if not options:
            return NO_RESULTS
        wanted = {key: _norm(value) for key, value in arguments.items()}

        def rank(index: int) -> tuple[int, int, int]:
            recorded_args = options[index][0]
            shared = sum(
                1 for key, value in recorded_args.items() if wanted.get(key) == _norm(value)
            )
            fresh = (tool_id, index) not in self._returned
            return (shared, int(fresh), -index)

        best = max(range(len(options)), key=rank)
        self._returned.add((tool_id, best))
        return options[best][1]


def _pilot_order(task_ids: list[str]) -> list[str]:
    return sorted(task_ids, key=lambda tid: hashlib.sha256(tid.encode("utf-8")).hexdigest())


def _tool_entry(
    tool_id: str,
    tools: dict[str, dict],
) -> dict:
    tool = tools.get(tool_id, {})
    schema = tool.get("input_schema") or {}
    return {
        "tool": tool_id,
        "server": tool_id.rsplit("/", 1)[0].strip("/"),
        "description": tool.get("description", "")[:MAX_DESCRIPTION_CHARS],
        "parameters": sorted((schema.get("properties") or {}).keys()),
        "required": schema.get("required") or [],
    }


def _handed_specs(
    enabled: list[str],
    atlas_ids: dict[str, str],
    tools: dict[str, dict],
) -> list[dict]:
    specs = []
    for name in enabled:
        tool = tools.get(atlas_ids.get(name, ""), {})
        schema = tool.get("input_schema") or {}
        if not schema.get("properties"):
            schema = {"type": "object", "properties": {}}
        specs.append(
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": tool.get("description", "")[:1000],
                    "parameters": schema,
                },
            }
        )
    return specs


class OllamaChat:
    """Ollama's chat endpoint with tools, at temperature 0 and a fixed seed."""

    def __init__(
        self,
        model: str,
        base_url: str,
    ) -> None:
        self.model = model
        self._http = httpx.Client(base_url=base_url, timeout=REQUEST_TIMEOUT_SECONDS)

    def send(
        self,
        messages: list[dict],
        tools: list[dict],
    ) -> dict:
        """Return Ollama's reply body for one step."""
        response = self._http.post(
            "/api/chat",
            json={
                "model": self.model,
                "stream": False,
                "think": False,
                "messages": messages,
                "tools": tools,
                "options": {
                    "temperature": TEMPERATURE,
                    "seed": SEED,
                    "num_ctx": NUM_CTX,
                    "num_batch": NUM_BATCH,
                },
            },
        )
        if response.status_code >= 400:
            logger.error(f"Ollama refused the request ({response.status_code}): {response.text}")
        response.raise_for_status()
        return response.json()


class SearchBackend:
    """One arm's search: memory's tools first, then the arm's ranked tools, cut to 10."""

    def __init__(
        self,
        rank: Callable[[str], list[str]],
        remembered: dict[str, list[str]],
        tools: dict[str, dict],
    ) -> None:
        self._rank = rank
        self._remembered = remembered
        self._tools = tools
        self.task_id = ""

    def search(
        self,
        query: str,
    ) -> list[dict]:
        """Return the top tools for one query, as the agent sees them."""
        ranked = self._rank(query[:MAX_QUERY_CHARS])
        merged = with_memory(self._remembered.get(self.task_id, []), ranked)
        return [_tool_entry(tool_id, self._tools) for tool_id in merged]


def _graph_rank(history: list[dict]) -> Callable[[str], list[str]]:
    snapshot, snapshot_sha = load_snapshot(SNAPSHOT)
    extraction = json.loads(EXTRACTION.read_text(encoding="utf-8"))
    if extraction["snapshot_sha256"] != snapshot_sha:
        raise ValueError("The extraction was built from another snapshot")
    extraction, _ = _merge_synonyms(extraction)
    embed = _minilm_embedder(DEFAULT_MINILM_PATH, MINILM_CACHE_FILE)
    search = GraphSearch(snapshot, extraction, embed)
    runner = GraphRunner(search, [], usage_links(history), embed, False, True)
    return lambda query: runner.rank(query)[0]


def _registry_rank(args: argparse.Namespace) -> Callable[[str], list[str]]:
    runner = _registry_runner(
        argparse.Namespace(
            registry_url=args.registry_url,
            client_credentials=args.client_credentials,
            id_map=args.id_map,
        )
    )
    return lambda query: runner.rank(query)[0]


def _handle_call(
    name: str,
    arguments: dict,
    replayer: Replayer,
    backend: SearchBackend | None,
    atlas_ids: dict[str, str],
    record: dict,
) -> str:
    if backend is None:
        tool_id = atlas_ids.get(name, name)
        record["calls"].append(tool_id)
        return replayer.call(tool_id, arguments)
    if name == "search_tools":
        record["searches"].append(str(arguments.get("query", "")))
        return json.dumps(backend.search(str(arguments.get("query", ""))), indent=1)
    if name == "call_tool":
        tool_id = str(arguments.get("tool", "")).strip()
        record["calls"].append(tool_id)
        return replayer.call(tool_id, _as_dict(arguments.get("arguments")))
    return f"Unknown function {name}. Use search_tools or call_tool."


def _run_task(
    chat: OllamaChat,
    prompt: str,
    tools_spec: list[dict],
    system: str,
    replayer: Replayer,
    backend: SearchBackend | None,
    atlas_ids: dict[str, str],
) -> dict:
    record: dict = {"calls": [], "searches": [], "steps": 0, "prompt_tokens": 0, "answer": ""}
    messages = [{"role": "system", "content": system}, {"role": "user", "content": prompt}]
    start = time.time()
    for _ in range(MAX_STEPS):
        body = chat.send(messages, tools_spec)
        record["steps"] += 1
        record["prompt_tokens"] += body.get("prompt_eval_count") or 0
        message = body["message"]
        messages.append(message)
        calls = message.get("tool_calls") or []
        if not calls:
            record["answer"] = message.get("content", "")
            break
        for call in calls:
            name = call["function"]["name"]
            arguments = _as_dict(call["function"].get("arguments"))
            text = _handle_call(name, arguments, replayer, backend, atlas_ids, record)
            messages.append({"role": "tool", "tool_name": name, "content": text[:MAX_OUTPUT_CHARS]})
    else:
        record["stopped"] = "step limit"
    record["seconds"] = round(time.time() - start, 1)
    return record


def _load_tasks(
    pilot: int,
    skip: int = 0,
) -> list[dict]:
    tasks = json.loads((ATLAS_DIR / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    test = {task["id"]: task for task in tasks if task["split"] == "test"}
    rows = {row["TASK"]: row for row in pl.read_parquet(ATLAS_PARQUET).iter_rows(named=True)}
    order = _pilot_order(list(test))
    order = order[skip:]
    chosen = order[:pilot] if pilot else order
    out = []
    for task_id in chosen:
        row = rows[task_id]
        out.append(
            {
                "id": task_id,
                "prompt": row["PROMPT"],
                "enabled": [
                    entry if isinstance(entry, str) else entry["name"]
                    for entry in json.loads(row["ENABLED_TOOLS"])
                ],
                "trajectory": json.loads(row["TRAJECTORY"]),
                "gold": test[task_id]["gold"],
            }
        )
    return out


def _snapshot_tools() -> tuple[dict[str, dict], dict[str, str]]:
    data = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    tools: dict[str, dict] = {}
    atlas_ids: dict[str, str] = {}
    for server in data["servers"]:
        for tool in server["tools"]:
            tools[tool["id"]] = tool
            if server["id"].startswith("/atlas/"):
                atlas_ids[f"{server['name']}_{tool['name']}"] = tool["id"]
    return tools, atlas_ids


def _done_keys(output: Path) -> set[tuple[str, str, str, int]]:
    if not output.exists():
        return set()
    keys = set()
    for line in output.read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        keys.add((row["task"], row["arm"], row["model"], row["run"]))
    return keys


def _backend(
    arm: str,
    args: argparse.Namespace,
    tools: dict[str, dict],
) -> SearchBackend | None:
    if arm == "handed":
        return None
    memory_run = json.loads(args.memory_run.read_text(encoding="utf-8"))
    remembered = {tid: r["remembered"] for tid, r in memory_run["results"].items()}
    if arm == "memory-graph":
        all_tasks = json.loads((ATLAS_DIR / "tasks.json").read_text(encoding="utf-8"))["tasks"]
        rank = _graph_rank([t for t in all_tasks if t["split"] == "history"])
    else:
        rank = _registry_rank(args)
    return SearchBackend(rank, remembered, tools)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run a local agent on MCP-Atlas with replayed tool outputs",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--arm",
        choices=ARMS,
        action="append",
        required=True,
        help="Repeat to run several arms, interleaved task by task",
    )
    parser.add_argument("--model", required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pilot", type=int, default=0, help="First N tasks by hash (0: all)")
    parser.add_argument("--skip", type=int, default=0, help="Skip the first N tasks by hash")
    parser.add_argument("--prompt", choices=sorted(SEARCH_PROMPTS), default="v1")
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--memory-run", type=Path, default=ATLAS_DIR / "run-tool-level-memory.json")
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    parser.add_argument("--registry-url", default="http://localhost")
    parser.add_argument(
        "--client-credentials",
        type=Path,
        default=_REPO_ROOT.parent / "brain-eval" / ".oauth-tokens" / "admin-bot.json",
    )
    parser.add_argument("--id-map", type=Path, default=ATLAS_DIR / "registry-ids.json")
    return parser.parse_args()


def _run_one(
    arm: str,
    task: dict,
    run: int,
    backends: dict[str, SearchBackend | None],
    chat: OllamaChat,
    args: argparse.Namespace,
    tools: dict[str, dict],
    atlas_ids: dict[str, str],
) -> dict:
    replayer = Replayer(task["trajectory"], atlas_ids)
    backend = backends[arm]
    if backend is None:
        spec, system = _handed_specs(task["enabled"], atlas_ids, tools), SYSTEM_HANDED
    else:
        backend.task_id = task["id"]
        spec, system = SEARCH_TOOLS_SPEC, SEARCH_PROMPTS[args.prompt]
    record = _run_task(chat, task["prompt"], spec, system, replayer, backend, atlas_ids)
    base = {"task": task["id"], "arm": arm, "model": args.model, "run": run}
    return {**base, "prompt_version": args.prompt, **record}


def main() -> int:
    """Run every chosen task for each arm, interleaved task by task, appending results."""
    args = _parse_args()
    tools, atlas_ids = _snapshot_tools()
    tasks = _load_tasks(args.pilot, args.skip)
    backends = {arm: _backend(arm, args, tools) for arm in args.arm}
    chat = OllamaChat(args.model, args.ollama_url)
    done = _done_keys(args.output)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    logger.info(f"{args.arm} with {args.model}, prompt {args.prompt}: {len(tasks)} tasks")
    start = time.time()
    for run in range(1, args.runs + 1):
        for index, task in enumerate(tasks, start=1):
            for arm in args.arm:
                if (task["id"], arm, args.model, run) in done:
                    continue
                row = _run_one(arm, task, run, backends, chat, args, tools, atlas_ids)
                with args.output.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(row) + "\n")
                logger.info(
                    f"[{index}/{len(tasks)}] {arm}: {row['steps']} steps, {row['seconds']} s"
                )
    logger.info(f"Finished in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

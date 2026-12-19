#!/usr/bin/env python3
"""Replay the registry's memory on MCP-Atlas: tool-level search plus ``worked_before``.

The registry's memory does not reorder search results; it adds a ``worked_before``
list of tools that worked for the caller's similar past searches. This replays
it offline with the registry's own functions and live settings:

- every history step is a past search that succeeded with the tools its task's
  reference trajectory called, with the task's request as its use case;
- every test task asks with its request as the use case (``steps`` and ``whole``),
  and per step by query vector alone (``steps_by_query``).

What the agent sees, ``worked_before`` first and then the tool-level results,
without repeats and cut to 10, is written in ``atlas_search.py``'s format.

Usage:
    uv run python scripts/graph/atlas_memory.py \\
        --tool-level .scratchpad/graph/atlas/run-tool-level.json \\
        --output .scratchpad/graph/atlas/run-tool-level-memory.json
"""

import argparse
import hashlib
import json
import logging
import sys
from datetime import UTC, datetime
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.atlas_search import (  # noqa: E402
    ATLAS_DIR,
    MAX_QUERY_CHARS,
    PER_STEP,
    merge_round_robin,
)
from graph.run_gate import (  # noqa: E402
    DEFAULT_MINILM_PATH,
    _minilm_embedder,
)
from registry.brain.constants import OUTCOME_SUCCEEDED  # noqa: E402
from registry.brain.memory import (  # noqa: E402
    cosine,
    use_case_scores,
    use_case_terms,
    worked_before_scored,
)
from registry.brain.schemas import (  # noqa: E402
    SearchRecord,
    ToolRef,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

# The registry's live settings (registry/core/config.py defaults; none overridden).
MIN_SCORE: float = 0.5
USE_CASE_MIN_SCORE: float = 0.3
MIN_OBS: int = 1
MAX_TOOLS: int = 8
CREATED_AT: datetime = datetime(2026, 12, 1, tzinfo=UTC)
SHARED_CALLER: str = "atlas-history"


def user_of(
    task_id: str,
    users: int,
) -> str:
    """The made-up user of a task: SHA-256 of its id, as a number, modulo ``users``."""
    if users <= 0:
        return SHARED_CALLER
    number = int(hashlib.sha256(task_id.encode("utf-8")).hexdigest(), 16)
    return f"user-{number % users}"


def _ref(tool_id: str) -> ToolRef:
    route, tool = tool_id.rsplit("/", 1)
    return ToolRef(route=route, tool=tool)


def _tool_id(ref: ToolRef) -> str:
    return f"{ref.route}/{ref.tool}"


def history_records(
    history: list[dict],
    steps: dict[str, list[str]],
    vectors: dict[str, list[float]],
    users: int = 0,
) -> list[SearchRecord]:
    """One succeeded search per history step, using the task's called tools."""
    records = []
    for task in history:
        caller = user_of(task["id"], users)
        use_case = task["prompt"][:MAX_QUERY_CHARS]
        used = [_ref(tool) for tool in task["calls"]]
        for index, step in enumerate(steps[task["id"]]):
            records.append(
                SearchRecord(
                    search_id=f"{task['id']}-{index}",
                    caller=caller,
                    created_at=CREATED_AT,
                    vector=vectors[step],
                    use_case_vector=vectors[use_case],
                    use_case_terms=use_case_terms(use_case),
                    used=used,
                    outcome=OUTCOME_SUCCEEDED,
                )
            )
    return records


def recall(
    records: list[SearchRecord],
    scores: list[float],
    min_score: float,
) -> list[str]:
    """The ``worked_before`` tools for one search, as tool ids."""
    entry = worked_before_scored(records, scores, min_score, MIN_OBS, MAX_TOOLS)
    return [_tool_id(ref) for ref in entry.tools] if entry else []


def with_memory(
    remembered: list[str],
    ranked: list[str],
) -> list[str]:
    """What the agent sees: remembered tools first, then the results, no repeats."""
    seen: list[str] = []
    for tool in remembered + ranked:
        if tool not in seen:
            seen.append(tool)
    return seen[:PER_STEP]


def _task_result(
    task: dict,
    steps: list[str],
    base: dict,
    records: list[SearchRecord],
    vectors: dict[str, list[float]],
) -> dict:
    use_case = task["prompt"][:MAX_QUERY_CHARS]
    scores = use_case_scores(records, vectors[use_case], use_case_terms(use_case))
    remembered = recall(records, scores, USE_CASE_MIN_SCORE)
    by_query = [
        recall(records, [cosine(r.vector, vectors[step]) for r in records], MIN_SCORE)
        for step in steps
    ]
    return {
        "whole": with_memory(remembered, base["whole"]),
        "whole_skills": [],
        "steps": with_memory(remembered, base["steps"]),
        "step_skills": [],
        "steps_by_query": with_memory(merge_round_robin(by_query), base["steps"]),
        "remembered": remembered,
    }


def main() -> int:
    """Replay the memory for every test task and write the run."""
    parser = argparse.ArgumentParser(
        description="Replay the registry's memory on MCP-Atlas",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--tool-level", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tasks", type=Path, default=ATLAS_DIR / "tasks.json")
    parser.add_argument("--steps", type=Path, default=ATLAS_DIR / "steps.json")
    parser.add_argument(
        "--users",
        type=int,
        default=0,
        help="Split history and test tasks over N made-up users; each test task recalls "
        "only its own user's searches (default: 0, one memory shared by all)",
    )
    parser.add_argument(
        "--max-records",
        type=int,
        default=0,
        help="Keep only the latest N history records, as the registry's brain_max_records "
        "does (default: 0, keep all)",
    )
    args = parser.parse_args()

    tasks = json.loads(args.tasks.read_text(encoding="utf-8"))["tasks"]
    steps = json.loads(args.steps.read_text(encoding="utf-8"))
    base = json.loads(args.tool_level.read_text(encoding="utf-8"))
    texts = {task["prompt"][:MAX_QUERY_CHARS] for task in tasks}
    texts |= {step for task in tasks for step in steps[task["id"]]}
    # Its own cache, so it never writes the file a running graph search reads.
    embed = _minilm_embedder(DEFAULT_MINILM_PATH, ATLAS_DIR / "memory-vectors.json")
    vectors = embed(sorted(texts))
    history = [task for task in tasks if task["split"] == "history"]
    records = history_records(history, steps, vectors, args.users)
    if args.max_records:
        records = records[-args.max_records :]
    logger.info(f"{len(records)} past searches from {len(history)} history tasks")
    results = {}
    for task in tasks:
        if task["split"] == base["settings"]["split"]:
            caller = user_of(task["id"], args.users)
            own = [record for record in records if record.caller == caller]
            results[task["id"]] = _task_result(
                task, steps[task["id"]], base["results"][task["id"]], own, vectors
            )
    memory = f"personal memory, {args.users} users" if args.users else "shared memory"
    settings = {**base["settings"], "memory": memory, "base_side": base["settings"]["side"]}
    output = {"settings": settings, "results": results}
    args.output.write_text(json.dumps(output, indent=1) + "\n", encoding="utf-8")
    with_any = sum(bool(r["remembered"]) for r in results.values())
    logger.info(f"Wrote {len(results)} tasks; {with_any} got worked_before tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Replay a run's searches through personal memory to choose its thresholds.

Phase 2 matches a new search to the caller's past searches by the cosine
similarity of their vectors. The agent writes its own short queries, so whether
two runs of one goal match is an empirical question. This replay answers it
without agent runs:

1. ``texts``: write every search query of a task report, for embedding.
2. Embed them with the registry's own model, inside the registry container:
   ``docker exec -i <registry> /app/.venv/bin/python - < embed_texts.py``
   reads the texts on stdin and writes vectors on stdout (see EMBED_SNIPPET).
3. ``score``: rebuild the tuning half's memory from the run's audit timeline
   with the registry's chain rule, then score ``registry.brain.memory`` for a
   grid of ``BRAIN_MIN_SCORE`` and ``BRAIN_INFERRED_MIN_OBS``: on each tuning
   task with memory from the other tuning tasks (to choose the thresholds),
   and on each hidden task with memory from all tuning tasks (to report).

Example usage:
    uv run python scripts/brain_eval/memory_replay.py texts \\
        evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json \\
        --output texts.json
    docker exec -i brain-eval-registry-1 /app/.venv/bin/python - < embed.py < texts.json > vectors.json
    export MONGODB_CONNECTION_STRING='mongodb://user:password@localhost:27017/?directConnection=true'
    uv run python scripts/brain_eval/memory_replay.py score \\
        evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json \\
        --vectors vectors.json --views views.json \\
        --since 2026-12-04T07:44:00 --until 2026-12-04T10:17:30 --output memory.json
"""

import argparse
import json
import logging
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (_SCRIPTS_DIR, _REPO_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from brain_eval.attribution import Event, attribute_chain, label_events  # noqa: E402
from brain_eval.attribution_check import (  # noqa: E402
    DEFAULT_CALLER,
    DEFAULT_COLLECTION,
    DEFAULT_DATABASE,
    _read_events,
    _with_pause,
)
from registry.brain.memory import worked_before  # noqa: E402
from registry.brain.schemas import SearchRecord, ToolRef  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

# The registry's defaults (registry/core/config.py) and the arm C harness pause.
CHAIN_GAP_SECONDS: float = 15.0
CHAIN_MAX_SEARCHES: int = 5
IDLE_SECONDS: float = 30.0
PAUSE_SECONDS: float = 35.0
MAX_TOOLS: int = 8
MIN_SCORES: tuple[float, ...] = (0.3, 0.4, 0.5, 0.6, 0.7, 0.75, 0.8)
MIN_OBS: tuple[int, ...] = (1, 2)
EMBED_SNIPPET: str = """import json, sys
from sentence_transformers import SentenceTransformer
texts = json.load(sys.stdin)
model = SentenceTransformer("/app/registry/models/all-MiniLM-L6-v2")
json.dump(model.encode(texts).tolist(), sys.stdout)
"""


def _texts(
    args: argparse.Namespace,
) -> None:
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    texts = sorted({query for task in report["tasks"] for query in task["searches"]})
    Path(args.output).write_text(json.dumps(texts, indent=2), encoding="utf-8")
    Path(args.output).with_name("embed.py").write_text(EMBED_SNIPPET, encoding="utf-8")
    logger.info(f"Wrote {len(texts)} distinct queries and embed.py next to them")


def _search_queries(
    events: list[Event],
    tasks: list[dict],
) -> dict[int, str]:
    """Map each search event's index to its query text: the task's k-th search is its k-th query."""
    queries = {task["task_id"]: list(task["searches"]) for task in tasks}
    used: dict[str, int] = defaultdict(int)
    texts = {}
    for index, event in enumerate(events):
        if event.kind != "search" or event.task is None:
            continue
        position = used[event.task]
        if position < len(queries[event.task]):
            texts[index] = queries[event.task][position]
        used[event.task] += 1
    return texts


def _tuning_records(
    events: list[Event],
    texts: dict[int, str],
    vectors: dict[str, list[float]],
    tuning: set[str],
) -> dict[str, list[SearchRecord]]:
    """Learned records of each tuning task, with tools from the registry's chain rule."""
    paused = _with_pause(events, PAUSE_SECONDS)
    owned = attribute_chain(paused, CHAIN_GAP_SECONDS, CHAIN_MAX_SEARCHES, IDLE_SECONDS)
    records: dict[str, list[SearchRecord]] = defaultdict(list)
    for index, calls in owned.items():
        task = paused[index].task
        if task not in tuning or index not in texts:
            continue
        tools = [
            ToolRef(route="/" + paused[i].tool.split("/")[0], tool=paused[i].tool.split("/", 1)[1])
            for i in calls
        ]
        records[task].append(
            SearchRecord(
                search_id=f"{task}-{index}",
                caller="eval",
                created_at=paused[index].time.replace(tzinfo=UTC),
                vector=vectors[texts[index]],
                used=tools,
                outcome="succeeded" if tools else "unused",
            )
        )
    return records


def _recall(
    memory: list[SearchRecord],
    queries: list[str],
    vectors: dict[str, list[float]],
    min_score: float,
    min_obs: int,
) -> set[str]:
    """Union of the tools worked_before returns for a task's queries, as server/tool."""
    tools: set[str] = set()
    for query in queries:
        entry = worked_before(memory, vectors[query], min_score, min_obs, MAX_TOOLS)
        if entry is not None:
            tools |= {f"{ref.route.strip('/')}/{ref.tool}" for ref in entry.tools}
    return tools


def _task_row(
    task: dict,
    recalled: set[str],
    view: set[str],
) -> dict[str, float]:
    expected = set(task["expected_tools"])
    return {
        "tasks": 1,
        "entry": float(bool(recalled)),
        "recalled_all": float(expected <= recalled),
        "shown_before": float(expected <= view),
        "shown_after": float(expected <= view | recalled),
        "recalled_tools": float(len(recalled)),
        "recalled_expected": float(len(recalled & expected)),
    }


def _slice_names(
    task: dict,
) -> list[str]:
    multi = len(task["expected_tools"]) > 1
    if task["split"] == "tuning":
        return ["tuning", "tuning, multi-step"] if multi else ["tuning"]
    if not task["goal_seen_in_tuning"]:
        return ["hidden, unseen goal"]
    names = ["hidden, seen goal"]
    return [*names, "hidden, seen goal, multi-step"] if multi else names


def _score_grid(
    tasks: list[dict],
    records: dict[str, list[SearchRecord]],
    vectors: dict[str, list[float]],
    views: dict[str, Any],
) -> dict[str, dict[str, dict[str, float]]]:
    all_tuning = [record for task_records in records.values() for record in task_records]
    table: dict[str, dict[str, dict[str, float]]] = {}
    for min_score in MIN_SCORES:
        for min_obs in MIN_OBS:
            sums: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
            for task in tasks:
                memory = all_tuning
                if task["split"] == "tuning":
                    memory = [
                        r for r in all_tuning if not r.search_id.startswith(task["task_id"] + "-")
                    ]
                recalled = _recall(memory, task["searches"], vectors, min_score, min_obs)
                view = {tool for v in views["tasks"][task["task_id"]]["views"] for tool in v}
                row = _task_row(task, recalled, view)
                for name in _slice_names(task):
                    for key, value in row.items():
                        sums[name][key] += value
            table[f"score {min_score} obs {min_obs}"] = {k: dict(v) for k, v in sums.items()}
    return table


def _print(
    table: dict[str, Any],
) -> None:
    for name in (
        "tuning, multi-step",
        "tuning",
        "hidden, seen goal, multi-step",
        "hidden, seen goal",
        "hidden, unseen goal",
    ):
        print(f"\n{name}")
        print(
            f"  {'thresholds':18} {'tasks':>5} {'entry':>6} {'recalled all':>13} {'shown before':>13} {'shown after':>12} {'precision':>10}"
        )
        for key, slices in table.items():
            row = slices.get(name)
            if not row:
                continue
            n = row["tasks"]
            precision = (
                row["recalled_expected"] / row["recalled_tools"] if row["recalled_tools"] else 0.0
            )
            print(
                f"  {key:18} {n:5.0f} {row['entry'] / n:6.2f} {row['recalled_all'] / n:13.2f} "
                f"{row['shown_before'] / n:13.2f} {row['shown_after'] / n:12.2f} {precision:10.2f}"
            )


def _score(
    args: argparse.Namespace,
) -> None:
    tasks = json.loads(Path(args.report).read_text(encoding="utf-8"))["tasks"]
    texts_list = json.loads(Path(args.texts).read_text(encoding="utf-8"))
    vectors = dict(
        zip(texts_list, json.loads(Path(args.vectors).read_text(encoding="utf-8")), strict=True)
    )
    views = json.loads(Path(args.views).read_text(encoding="utf-8"))
    events, missing = label_events(_read_events(args), tasks)
    texts = _search_queries(events, tasks)
    tuning = {task["task_id"] for task in tasks if task["split"] == "tuning"}
    records = _tuning_records(events, texts, vectors, tuning)
    logger.info(
        f"{sum(len(r) for r in records.values())} tuning search records from {len(records)} tasks"
    )
    table = _score_grid(tasks, records, vectors, views)
    Path(args.output).write_text(json.dumps(table, indent=2), encoding="utf-8")
    _print(table)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Example usage:")[1],
    )
    parser.add_argument("--debug", action="store_true", help="Log at DEBUG level")
    commands = parser.add_subparsers(dest="command", required=True)
    texts = commands.add_parser("texts", help="Write a report's distinct search queries")
    texts.add_argument("report")
    texts.add_argument("--output", required=True)
    score = commands.add_parser("score", help="Score memory thresholds on the run's timeline")
    score.add_argument("report")
    score.add_argument("--texts", required=True, help="The texts.json written by 'texts'")
    score.add_argument("--vectors", required=True, help="Vectors for those texts, in order")
    score.add_argument("--views", required=True, help="views.json from replay_views.py")
    score.add_argument("--since", type=datetime.fromisoformat, required=True)
    score.add_argument("--until", type=datetime.fromisoformat, required=True)
    score.add_argument("--caller", default=DEFAULT_CALLER)
    score.add_argument("--database", default=DEFAULT_DATABASE)
    score.add_argument("--collection", default=DEFAULT_COLLECTION)
    score.add_argument("--output", required=True)
    return parser.parse_args()


def main() -> int:
    """Run one subcommand."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    {"texts": _texts, "score": _score}[args.command](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())

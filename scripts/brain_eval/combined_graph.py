#!/usr/bin/env python3
"""Replay a combined tool graph: metadata links, use links and memory together.

The graph-link replay (finding 38) scored each kind of link alone. A real
graph would merge them and cap how many tools it adds to a search. This replay
does that on a filed run, with no agent runs:

1. ``chains``: read the run's audit timeline, give each search the tool calls
   of its chain with the registry's rule (``registry/core/config.py``
   defaults), and write every search's query and tools. This is what the
   brain's learning pass would store, so later steps need no database.
2. ``score``: build each kind of link, merge them with ``graph_links.combine``
   for a fixed set of mixes and caps, and report per slice how often every
   expected tool appears and what the additions cost. Two kinds learn from
   the tuning half: ``follows`` (tools one search's chain led to, linked to
   each other) and ``memory`` (the brain as built, ``worked_before`` on query
   vectors). A tuning task is scored with neither seeing its own chains.

Example usage:
    export MONGODB_CONNECTION_STRING='mongodb://user:password@localhost:27017/?directConnection=true'
    uv run python scripts/brain_eval/combined_graph.py chains \\
        evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json \\
        --since 2026-12-04T07:44:00 --until 2026-12-04T10:17:30 --output chains.json
    uv run python scripts/brain_eval/combined_graph.py score \\
        evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json \\
        --views ../2026-12-04-graph-link-replay/views.json --chains chains.json \\
        --texts ../2026-12-04-memory-replay/texts.json \\
        --vectors ../2026-12-04-memory-replay/vectors.json --output scores.json
"""

import argparse
import json
import logging
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (_SCRIPTS_DIR, _REPO_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from brain_eval import build_corpus  # noqa: E402
from brain_eval.attribution import attribute_chain, label_events  # noqa: E402
from brain_eval.attribution_check import (  # noqa: E402
    DEFAULT_CALLER,
    DEFAULT_COLLECTION,
    DEFAULT_DATABASE,
    _read_events,
    _with_pause,
)
from brain_eval.fake_servers import load_corpus  # noqa: E402
from brain_eval.graph_links import (  # noqa: E402
    Links,
    build_links,
    combine,
    link_groups,
    link_scores,
    score_task,
)
from brain_eval.memory_replay import (  # noqa: E402
    CHAIN_GAP_SECONDS,
    CHAIN_MAX_SEARCHES,
    IDLE_SECONDS,
    MAX_TOOLS,
    PAUSE_SECONDS,
    _search_queries,
)
from brain_eval.replay_views import _slices, _tool_infos  # noqa: E402
from registry.brain.memory import worked_before  # noqa: E402
from registry.brain.schemas import SearchRecord, ToolRef  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

# The registry's chosen memory thresholds (finding 40).
MIN_SCORE: float = 0.5
MIN_OBS: int = 1
METADATA_KINDS: tuple[str, ...] = ("server", "params", "words", "skills")
LIMITS: tuple[int, ...] = (3, 5, 8)
# Each mix names its kinds and weights. Fixed before scoring, not tuned.
REALISTIC: dict[str, float] = {
    "memory": 1.0,
    "follows": 1.0,
    "params": 1.0,
    "words": 1.0,
    "server": 1.0,
}
MIXES: dict[str, dict[str, float]] = {
    "memory (as built)": {"memory": 1.0},
    "follows": {"follows": 1.0},
    "params": {"params": 1.0},
    "params+words": {"params": 1.0, "words": 1.0},
    "follows+params+words": {"follows": 1.0, "params": 1.0, "words": 1.0},
    "memory+follows+params+words": {"memory": 1.0, "follows": 1.0, "params": 1.0, "words": 1.0},
    "all realistic": REALISTIC,
    "all realistic, use x2": {**REALISTIC, "memory": 2.0, "follows": 2.0},
    "skills (best case)": {"skills": 1.0},
    "all realistic + skills": {**REALISTIC, "skills": 1.0},
}
REPORT_SLICES: tuple[str, ...] = (
    "split tuning",
    "split hidden",
    "hidden, seen goal, multi-step",
    "hidden, unseen goal",
    "3 expected tools",
)


def _chains(
    args: argparse.Namespace,
) -> None:
    tasks = json.loads(Path(args.report).read_text(encoding="utf-8"))["tasks"]
    split = {task["task_id"]: task["split"] for task in tasks}
    events, missing = label_events(_read_events(args), tasks)
    texts = _search_queries(events, tasks)
    paused = _with_pause(events, PAUSE_SECONDS)
    owned = attribute_chain(paused, CHAIN_GAP_SECONDS, CHAIN_MAX_SEARCHES, IDLE_SECONDS)
    searches = [
        {
            "task": paused[index].task,
            "split": split.get(paused[index].task or ""),
            "time": paused[index].time.isoformat(),
            "query": texts[index],
            "tools": [paused[i].tool for i in calls],
        }
        for index, calls in owned.items()
        if index in texts
    ]
    output = {
        "report": args.report,
        "pause_seconds": PAUSE_SECONDS,
        "chain": [CHAIN_GAP_SECONDS, CHAIN_MAX_SEARCHES, IDLE_SECONDS],
        "missing_invocations": missing,
        "searches": searches,
    }
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    logger.info(f"Wrote {len(searches)} searches; {missing} reported calls not in the timeline")


def _record(
    search: dict[str, Any],
    vectors: dict[str, list[float]],
) -> SearchRecord:
    tools = [ToolRef(route="/" + t.split("/")[0], tool=t.split("/", 1)[1]) for t in search["tools"]]
    return SearchRecord(
        search_id=f"{search['task']}-{search['time']}",
        caller="eval",
        created_at=datetime.fromisoformat(search["time"]).replace(tzinfo=UTC),
        vector=vectors[search["query"]],
        used=tools,
        outcome="succeeded" if tools else "unused",
    )


class _Learned:
    """What the tuning half teaches, with a task's own chains left out when it is scored."""

    def __init__(
        self,
        searches: list[dict[str, Any]],
        vectors: dict[str, list[float]],
    ) -> None:
        self._tuning = [s for s in searches if s["split"] == "tuning"]
        self._vectors = vectors
        self._cache: dict[str | None, tuple[Links, list[SearchRecord]]] = {}

    def for_task(
        self,
        task: dict[str, Any],
    ) -> tuple[Links, list[SearchRecord]]:
        """The follows links and memory records a task may see."""
        left_out = task["task_id"] if task["split"] == "tuning" else None
        if left_out not in self._cache:
            kept = [s for s in self._tuning if s["task"] != left_out]
            follows = link_groups(s["tools"] for s in kept if len(set(s["tools"])) > 1)
            records = [_record(s, self._vectors) for s in kept]
            self._cache[left_out] = (follows, records)
        return self._cache[left_out]


def _memory_scores(
    records: list[SearchRecord],
    vector: list[float],
    view: list[str],
) -> dict[str, float]:
    entry = worked_before(records, vector, MIN_SCORE, MIN_OBS, MAX_TOOLS)
    if entry is None:
        return {}
    ranked = [f"{ref.route.strip('/')}/{ref.tool}" for ref in entry.tools]
    shown = set(view)
    return {tool: 1.0 / (rank + 1) for rank, tool in enumerate(ranked) if tool not in shown}


def _view_scores(
    view: list[str],
    query: str,
    static: dict[str, Links],
    follows: Links,
    records: list[SearchRecord],
    vectors: dict[str, list[float]],
) -> dict[str, dict[str, float]]:
    scored = {kind: link_scores(view, links) for kind, links in static.items()}
    scored["follows"] = link_scores(view, follows)
    scored["memory"] = _memory_scores(records, vectors[query], view)
    return scored


def _score_tasks(
    tasks: list[dict[str, Any]],
    views: dict[str, Any],
    static: dict[str, Links],
    learned: _Learned,
    vectors: dict[str, list[float]],
    read_only: dict[str, bool],
) -> dict[str, dict[str, dict[str, int]]]:
    sums: dict[str, dict[str, Counter]] = defaultdict(lambda: defaultdict(Counter))
    for task in tasks:
        entry = views["tasks"][task["task_id"]]
        follows, records = learned.for_task(task)
        scored = [
            _view_scores(view, query, static, follows, records, vectors)
            for view, query in zip(entry["views"], entry["queries"], strict=True)
        ]
        for mix, weights in MIXES.items():
            for limit in LIMITS:
                extra = [combine(s, weights, limit) for s in scored]
                score = score_task(task["expected_tools"], entry["views"], extra, read_only)
                for name in _slices(task):
                    sums[f"{mix} +{limit}"][name].update(
                        tasks=1,
                        before=score.shown_before,
                        after=score.shown_after,
                        added=score.added,
                        added_expected=score.added_expected,
                        added_writes=score.added_writes,
                        queries=score.queries,
                    )
    return {key: {name: dict(c) for name, c in slices.items()} for key, slices in sums.items()}


def _print_table(
    table: dict[str, Any],
) -> None:
    for name in REPORT_SLICES:
        print(f"\n{name}")
        print(
            f"  {'mix':34} {'tasks':>5} {'before':>7} {'after':>7} {'rescued':>8} "
            f"{'added/q':>8} {'useful':>7} {'writes/q':>9}"
        )
        for key, slices in table.items():
            row = slices.get(name)
            if not row:
                continue
            tasks, queries = row["tasks"], max(row.get("queries", 0), 1)
            added = row.get("added", 0)
            useful = row.get("added_expected", 0) / added if added else 0.0
            rescued = row.get("after", 0) - row.get("before", 0)
            print(
                f"  {key:34} {tasks:5} {row.get('before', 0) / tasks:7.3f} "
                f"{row.get('after', 0) / tasks:7.3f} {rescued:8} {added / queries:8.1f} "
                f"{useful:7.1%} {row.get('added_writes', 0) / queries:9.2f}"
            )


def _score(
    args: argparse.Namespace,
) -> None:
    corpus = load_corpus(Path(args.corpus))
    tasks = json.loads(Path(args.report).read_text(encoding="utf-8"))["tasks"]
    views = json.loads(Path(args.views).read_text(encoding="utf-8"))
    searches = json.loads(Path(args.chains).read_text(encoding="utf-8"))["searches"]
    texts = json.loads(Path(args.texts).read_text(encoding="utf-8"))
    vectors_list = json.loads(Path(args.vectors).read_text(encoding="utf-8"))
    vectors = dict(zip(texts, vectors_list, strict=True))
    tools = _tool_infos(corpus)
    skill_tools = [skill.tools for skill in corpus.skills]
    static = {kind: build_links(kind, tools, skill_tools=skill_tools) for kind in METADATA_KINDS}
    learned = _Learned(searches, vectors)
    read_only = {tool.id: tool.read_only for tool in tools}
    table = _score_tasks(tasks, views, static, learned, vectors, read_only)
    output = {"mixes": MIXES, "limits": LIMITS, "min_score": MIN_SCORE, "table": table}
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    _print_table(table)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Example usage:")[1],
    )
    parser.add_argument("--debug", action="store_true", help="Log at DEBUG level")
    parser.add_argument("--corpus", default=str(build_corpus.CORPUS_FILE), help="Corpus file")
    commands = parser.add_subparsers(dest="command", required=True)
    chains = commands.add_parser("chains", help="Write each search's chain of tools")
    chains.add_argument("report", help="tasks.json of the run")
    chains.add_argument("--since", type=datetime.fromisoformat, required=True)
    chains.add_argument("--until", type=datetime.fromisoformat, required=True)
    chains.add_argument("--caller", default=DEFAULT_CALLER)
    chains.add_argument("--database", default=DEFAULT_DATABASE)
    chains.add_argument("--collection", default=DEFAULT_COLLECTION)
    chains.add_argument("--output", required=True)
    score = commands.add_parser("score", help="Score the link mixes")
    score.add_argument("report", help="tasks.json of the run")
    score.add_argument("--views", required=True, help="views.json from replay_views.py")
    score.add_argument("--chains", required=True, help="chains.json from 'chains'")
    score.add_argument("--texts", required=True, help="texts.json from memory_replay.py")
    score.add_argument("--vectors", required=True, help="Vectors for those texts, in order")
    score.add_argument("--output", required=True)
    return parser.parse_args()


def main() -> int:
    """Run one subcommand."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    {"chains": _chains, "score": _score}[args.command](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())

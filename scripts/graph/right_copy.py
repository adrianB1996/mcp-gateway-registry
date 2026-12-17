#!/usr/bin/env python3
"""Score step 4 of the next-steps plan: calls to the wrong instance, per search.

A copy is a padding server of the look-alike corpus whose name starts with a
record server's name and a hyphen (``ledgerline-emea``). No task expects a
copy's tool, so a task run that calls one has called the wrong instance
(finding 65 of the earlier eval). Completion, steps, searches and time come
from the same ``tasks.json`` reports.

Per search, each task's mean over its runs is paired against the baseline's,
with the paired bootstrap and sign-flip of ``atlas_score.py``.

Usage:
    uv run python scripts/graph/right_copy.py \\
        --corpus .scratchpad/graph/lookalike/corpus-enterprise-lookalike-5000.json \\
        --runs-dir evaluations/knowledge-graph-search/runs \\
        --search tool-level=rc-tool-level-1,rc-tool-level-2,rc-tool-level-3 \\
        --search graph-pruned=rc-graph-pruned-1,rc-graph-pruned-2,rc-graph-pruned-3
"""

import argparse
import ast
import json
import random
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from graph.atlas_score import (  # noqa: E402
    SEED,
    _bootstrap,
    _sign_flip,
)

MEASURES: tuple[str, ...] = ("wrong_instance", "completed", "steps", "searches", "seconds")


def copy_servers(
    corpus: dict,
) -> set[str]:
    """Names of the corpus's look-alike copies of record servers."""
    records = [s["name"] for s in corpus["servers"] if not s.get("padding")]
    copies = set()
    for server in corpus["servers"]:
        if server.get("padding") and any(server["name"].startswith(r + "-") for r in records):
            copies.add(server["name"])
    return copies


def _as_list(
    value: object,
) -> list[str]:
    if isinstance(value, list):
        return [str(v) for v in value]
    if isinstance(value, str) and value.startswith("["):
        return [str(v) for v in ast.literal_eval(value)]
    return []


def task_measures(
    run: dict,
    copies: set[str],
) -> dict[str, float]:
    """The step 4 measures for one task run."""
    called = _as_list(run.get("called"))
    wrong = any(call.split("/", 1)[0] in copies for call in called)
    return {
        "wrong_instance": float(wrong),
        "completed": float(run.get("completed") or 0.0),
        "steps": float(run.get("steps") or 0),
        "searches": float(len(run.get("searches") or [])),
        "seconds": float(run.get("elapsed_seconds") or 0.0),
    }


def _load(
    runs_dir: Path,
    names: list[str],
    copies: set[str],
) -> dict[str, dict[str, float]]:
    """Each task's mean over the named runs, by task id."""
    per_task: dict[str, list[dict[str, float]]] = defaultdict(list)
    for name in names:
        report = json.loads((runs_dir / name / "tasks.json").read_text(encoding="utf-8"))
        for run in report["tasks"]:
            per_task[run["task_id"]].append(task_measures(run, copies))
    return {
        task: {m: statistics.mean(r[m] for r in runs) for m in MEASURES}
        for task, runs in per_task.items()
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Score calls to the wrong instance per search (step 4)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument(
        "--search", action="append", required=True, help="label=run1,run2,...; first is baseline"
    )
    return parser.parse_args()


def main() -> int:
    """Print each search's means and its paired difference from the first search."""
    args = _parse_args()
    copies = copy_servers(json.loads(args.corpus.read_text(encoding="utf-8")))
    searches = {}
    for spec in args.search:
        label, names = spec.split("=", 1)
        searches[label] = _load(args.runs_dir, names.split(","), copies)
    labels = list(searches)
    base = searches[labels[0]]
    print(f"{len(copies)} copy servers; baseline {labels[0]}")
    print("search          measure          n   base   this   diff  95% interval       p")
    for label in labels[1:]:
        tasks = sorted(set(base) & set(searches[label]))
        for measure in MEASURES:
            diffs = [searches[label][t][measure] - base[t][measure] for t in tasks]
            rng = random.Random(SEED)  # nosec B311 - resampling, not security
            low, high = _bootstrap(diffs, rng)
            p = _sign_flip(diffs, rng)
            a = statistics.mean(base[t][measure] for t in tasks)
            b = statistics.mean(searches[label][t][measure] for t in tasks)
            print(
                f"{label:15} {measure:15} {len(tasks):3} {a:6.3f} {b:6.3f} {b - a:+6.3f} "
                f"[{low:+.3f}, {high:+.3f}] {p:.4f}"
            )
    return 0


if __name__ == "__main__":
    sys.exit(main())

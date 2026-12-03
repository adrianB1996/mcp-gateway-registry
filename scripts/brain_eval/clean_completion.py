#!/usr/bin/env python3
"""Clean completion: a task done without an unrequested change.

A task counts as completed when the agent called every tool it expects; extra
calls are free. That lets a run count a task whose agent also voided an invoice
nobody asked about. Clean completion also requires no call to a tool that
changes something (``read_only`` false in the corpus) unless the task expects
that tool. A gateway that leads agents to the wrong tool should lose here even
when the agent eventually calls the right one too.

It is computed from a filed whole-task report and its corpus, so it needs no
new run and applies to every report filed before it existed.

Usage:
    # Completion and clean completion for filed runs
    uv run python scripts/brain_eval/clean_completion.py \\
        evaluations/knowledge-graph-search/runs/*/tasks.json

    # A scale run: pass its padded corpus
    uv run python scripts/brain_eval/clean_completion.py run/tasks.json --corpus corpus_10000.json
"""

import argparse
import copy
import json
import logging
import statistics
import sys
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from brain_eval.build_corpus import CORPUS_FILE  # noqa: E402
from brain_eval.corpus import Corpus  # noqa: E402
from brain_eval.fake_servers import load_corpus  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

CLEAN_METRIC: str = "clean_completed"


def write_tools(
    corpus: Corpus,
) -> set[str]:
    """Return every tool that changes something, as server/tool."""
    return {
        f"{server.name}/{tool.name}"
        for server in corpus.servers
        for tool in server.tools
        if not tool.read_only
    }


def unrequested_writes(
    task: dict[str, Any],
    writes: set[str],
) -> list[str]:
    """Return the task's calls to tools that change something and were not expected."""
    expected = set(task["expected_tools"])
    return [tool for tool in task["called"] if tool in writes and tool not in expected]


def add_clean_completion(
    report: dict[str, Any],
    corpus: Corpus,
) -> dict[str, Any]:
    """Return a copy of a whole-task report with clean completion added.

    Each task gains ``unrequested_writes`` and ``clean_completed``; the report
    gains ``clean_completion``, the mean over task runs. Existing fields are
    unchanged.
    """
    writes = write_tools(corpus)
    enriched = copy.deepcopy(report)
    for task in enriched["tasks"]:
        task["unrequested_writes"] = unrequested_writes(task, writes)
        task[CLEAN_METRIC] = float(task["completed"] == 1.0 and not task["unrequested_writes"])
    tasks = enriched["tasks"]
    enriched["clean_completion"] = (
        round(statistics.fmean(task[CLEAN_METRIC] for task in tasks), 4) if tasks else 0.0
    )
    return enriched


def summary_line(
    name: str,
    report: dict[str, Any],
) -> str:
    """Return one table row: tasks, completion, clean completion, unrequested writes."""
    tasks = report["tasks"]
    completion = statistics.fmean(task["completed"] for task in tasks) if tasks else 0.0
    writes = sum(len(task["unrequested_writes"]) for task in tasks)
    affected = sum(1 for task in tasks if task["unrequested_writes"])
    return (
        f"| {name} | {len(tasks)} | {completion:.3f} | {report['clean_completion']:.3f} "
        f"| {writes} in {affected} tasks |"
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Report completion and clean completion for filed whole-task reports.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  uv run python scripts/brain_eval/clean_completion.py evaluations/knowledge-graph-search/runs/*/tasks.json
  uv run python scripts/brain_eval/clean_completion.py run/tasks.json --corpus corpus_10000.json
""",
    )
    parser.add_argument("reports", type=Path, nargs="+", help="Whole-task report files")
    parser.add_argument(
        "--corpus", type=Path, default=CORPUS_FILE, help=f"Corpus file (default: {CORPUS_FILE})"
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    return parser.parse_args()


def main() -> int:
    """Print a markdown table of completion and clean completion; return the exit code."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    corpus = load_corpus(args.corpus)
    rows = ["| Run | Task runs | Completion | Clean completion | Unrequested writes |"]
    rows.append("|---|---|---|---|---|")
    for path in args.reports:
        report = json.loads(path.read_text(encoding="utf-8"))
        if "tasks" not in report:
            logger.warning(f"{path} is not a whole-task report; skipped")
            continue
        name = path.parent.name if path.name in ("tasks.json", "report.json") else path.stem
        rows.append(summary_line(name, add_clean_completion(report, corpus)))
    print("\n".join(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())

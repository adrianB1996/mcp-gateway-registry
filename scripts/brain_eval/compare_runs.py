#!/usr/bin/env python3
"""Compare two eval reports item by item, with a paired confidence interval.

Takes two reports of the same kind, from ``run_tasks.py`` (whole tasks) or
``run_retrieval.py`` (lookups), pairs them on the items both contain, and
prints how much the second run differs from the first: the mean difference, a
paired bootstrap 95% interval, how many items each run won, and the same
figures for each slice (expected tool count and split for tasks, category for
lookups).

Pairing is what makes small runs informative: each item is compared with
itself, so item difficulty cancels out. Two runs are only comparable on the
same corpus, and whole-task runs only on the same model; the script warns when
they differ.

Learning-curve runs (``run_baseline.py --rounds``) are sliced by round, repeated
and held-out goals apart, and get one more line: whether B's gain over A on
repeated goals is larger in the last round than in round 1, paired by goal.

Usage:
    # Did the change help? Baseline first, candidate second.
    uv run python scripts/brain_eval/compare_runs.py \\
        evaluations/knowledge-graph-search/runs/2026-11-29-tasks-arm-a-nemotron/report.json \\
        candidate.json

    # Retrieval reports, scored on top-1 hits instead of NDCG
    uv run python scripts/brain_eval/compare_runs.py base.json new.json --metric hit_at_1

    # Whole tasks, scored on the share of each task's expected tools the agent called
    uv run python scripts/brain_eval/compare_runs.py base.json new.json --metric needed_tools
"""

import argparse
import json
import logging
import statistics
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

from pydantic import BaseModel

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from brain_eval.metrics import paired_bootstrap  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

# needed_tools is derived from each task run: the share of its expected tools it called.
TASK_METRICS: tuple[str, ...] = ("completed", "clean_completed", "needed_tools")
RETRIEVAL_METRICS: tuple[str, ...] = ("ndcg", "recall", "reciprocal_rank", "hit_at_1")
# Report file names inside an evaluations run folder; such a run is named by its folder.
RUN_REPORT_NAMES: tuple[str, ...] = ("report.json", "retrieval.json", "tasks.json")


class CompareError(ValueError):
    """The two reports cannot be compared."""


class SliceComparison(BaseModel):
    """Paired comparison over one slice of the shared items."""

    name: str
    n: int
    mean_a: float
    mean_b: float
    difference: float
    ci_low: float
    ci_high: float
    wins_b: int
    wins_a: int


class Comparison(BaseModel):
    """Everything compare_runs reports for two runs."""

    kind: str
    metric: str
    label_a: str
    label_b: str
    only_in_a: int
    only_in_b: int
    warnings: list[str]
    overall: SliceComparison
    slices: dict[str, list[SliceComparison]]
    learning: SliceComparison | None = None


def report_kind(
    report: dict[str, Any],
) -> str:
    """Return "tasks" or "retrieval" from a report's shape.

    Raises:
        CompareError: The JSON is neither kind of report.
    """
    if "tasks" in report and "overall" in report:
        return "tasks"
    if "items" in report and "categories" in report:
        return "retrieval"
    raise CompareError("Not a run_tasks.py or run_retrieval.py report")


def _goal_labels(
    task: dict[str, Any],
) -> dict[str, str]:
    """Label a task by whether its goal was seen in tuning, the slices Phase 2 is judged on."""
    if task["split"] != "hidden" or "goal_seen_in_tuning" not in task:
        return {}
    seen = "hidden, seen goal" if task["goal_seen_in_tuning"] else "hidden, unseen goal"
    labels = {"goal": seen}
    if task["goal_seen_in_tuning"]:
        steps = "multi-step" if len(task["expected_tools"]) > 1 else "one step"
        labels["seen goal"] = f"hidden, seen goal, {steps}"
    return labels


def merge_task_reports(
    reports: list[dict[str, Any]],
) -> dict[str, Any]:
    """Combine several task runs of one arm into one report whose tasks repeat.

    Each task's score is then its mean over the runs, so a comparison pairs each
    task's average across runs, which shrinks the run-to-run noise of a single
    pair (finding 37). Settings come from the first report.

    Raises:
        CompareError: The list is empty, or a report is not a task report.
    """
    if not reports:
        raise CompareError("No reports to merge")
    for report in reports:
        if report_kind(report) != "tasks":
            raise CompareError("Only whole-task reports can be merged; retrieval is deterministic")
    merged = dict(reports[0])
    merged["tasks"] = [task for report in reports for task in report["tasks"]]
    merged["merged_runs"] = len(reports)
    return merged


def _task_value(
    task: dict[str, Any],
    metric: str,
) -> float:
    """Score one task run: a stored field, or for needed_tools the share of expected tools called."""
    if metric != "needed_tools":
        return float(task[metric])
    expected = set(task["expected_tools"])
    if not expected:
        return 1.0
    return len(expected & set(task.get("called") or [])) / len(expected)


def _task_scores(
    report: dict[str, Any],
    metric: str,
) -> dict[str, tuple[float, dict[str, str]]]:
    """Map task id to its score (the mean over repeats) and its slice labels."""
    runs: dict[str, list[float]] = defaultdict(list)
    labels: dict[str, dict[str, str]] = {}
    for task in report["tasks"]:
        runs[task["task_id"]].append(_task_value(task, metric))
        if task.get("round") is not None:
            # The tuning and hidden split means nothing in a learning-curve run.
            kind = "held-out" if task.get("held_out") else "repeated"
            labels[task["task_id"]] = {
                "expected tools": str(len(task["expected_tools"])),
                "round": f"round {task['round']}, {kind}",
            }
            continue
        labels[task["task_id"]] = {
            "expected tools": str(len(task["expected_tools"])),
            "split": task["split"],
            **_goal_labels(task),
        }
    return {
        task_id: (statistics.fmean(values), labels[task_id]) for task_id, values in runs.items()
    }


def _unit_round_scores(
    report: dict[str, Any],
    metric: str,
) -> dict[tuple[str, int], float]:
    """Map (goal unit, round) to the mean score of its repeated-goal tasks over runs."""
    runs: dict[tuple[str, int], list[float]] = defaultdict(list)
    for task in report["tasks"]:
        if task.get("round") is None or task.get("held_out") or not task.get("unit"):
            continue
        runs[(task["unit"], task["round"])].append(_task_value(task, metric))
    return {key: statistics.fmean(values) for key, values in runs.items()}


def learning_gain(
    a: dict[str, Any],
    b: dict[str, Any],
    metric: str = "completed",
) -> SliceComparison | None:
    """Compare B's gain over A on repeated goals in the last round with that in round 1.

    For each repeated goal unit both runs have in both rounds, the gain is B's
    score minus A's. The comparison's "A" column is the round 1 gain, its "B"
    column the last round's, and its difference how much the gain grew, with a
    paired bootstrap interval. This is the first criterion of the
    learning-curve test.

    Returns:
        The comparison, or None when the reports are not learning-curve runs.
    """
    scores_a, scores_b = _unit_round_scores(a, metric), _unit_round_scores(b, metric)
    rounds = sorted({number for _, number in scores_a} & {number for _, number in scores_b})
    if len(rounds) < 2:
        return None
    first, last = rounds[0], rounds[-1]
    both = scores_a.keys() & scores_b.keys()
    units = sorted(unit for unit, number in both if number == first and (unit, last) in both)
    if not units:
        return None
    early = {unit: scores_b[(unit, first)] - scores_a[(unit, first)] for unit in units}
    late = {unit: scores_b[(unit, last)] - scores_a[(unit, last)] for unit in units}
    return _slice(f"gain, round {last} minus round {first}", units, early, late)


def _retrieval_scores(
    report: dict[str, Any],
    metric: str,
) -> dict[str, tuple[float, dict[str, str]]]:
    """Map lookup id to its score and its category."""
    return {
        item["id"]: (float(item["scores"][metric]), {"category": item["category"]})
        for item in report["items"]
    }


def _warnings(
    kind: str,
    a: dict[str, Any],
    b: dict[str, Any],
) -> list[str]:
    """Name the settings that make two runs not comparable."""
    found = []
    if a.get("corpus_sha256") != b.get("corpus_sha256"):
        found.append("The runs used different corpus files")
    if kind == "tasks":
        if (a.get("model"), a.get("model_digest")) != (b.get("model"), b.get("model_digest")):
            found.append(
                f"The runs used different models: {a.get('model')} and {b.get('model')}. "
                "That compares models, not search"
            )
        if a.get("system_prompt") != b.get("system_prompt"):
            found.append("The runs used different system prompts")
    return found


def _slice(
    name: str,
    ids: list[str],
    scores_a: dict[str, float],
    scores_b: dict[str, float],
) -> SliceComparison:
    """Compare the two runs on one set of shared item ids."""
    a = [scores_a[item] for item in ids]
    b = [scores_b[item] for item in ids]
    paired = paired_bootstrap(a, b)
    return SliceComparison(
        name=name,
        n=len(ids),
        mean_a=round(paired.mean_a, 4),
        mean_b=round(paired.mean_b, 4),
        difference=round(paired.mean_difference, 4),
        ci_low=round(paired.ci_low, 4),
        ci_high=round(paired.ci_high, 4),
        wins_b=sum(1 for x, y in zip(a, b, strict=True) if y > x),
        wins_a=sum(1 for x, y in zip(a, b, strict=True) if x > y),
    )


def compare(
    a: dict[str, Any],
    b: dict[str, Any],
    metric: str | None = None,
    label_a: str = "A",
    label_b: str = "B",
) -> Comparison:
    """Compare run b against run a on the items both contain.

    Args:
        a: The baseline report.
        b: The candidate report.
        metric: Score to compare. Defaults to "completed" for tasks and
            "ndcg" for lookups.
        label_a: Name for run a in the output.
        label_b: Name for run b in the output.

    Returns:
        The overall and per-slice comparison, with any comparability warnings.

    Raises:
        CompareError: The reports are of different kinds, the metric does not
            apply, or they share no items.
    """
    kind = report_kind(a)
    if report_kind(b) != kind:
        raise CompareError("One report is whole tasks and the other is retrieval")
    allowed = TASK_METRICS if kind == "tasks" else RETRIEVAL_METRICS
    metric = metric or allowed[0]
    if metric not in allowed:
        raise CompareError(f"Metric '{metric}' does not apply to {kind}; use one of {allowed}")
    extract = _task_scores if kind == "tasks" else _retrieval_scores
    items_a, items_b = extract(a, metric), extract(b, metric)
    shared = [item for item in items_a if item in items_b]
    if not shared:
        raise CompareError("The reports share no items")
    scores_a = {item: items_a[item][0] for item in shared}
    scores_b = {item: items_b[item][0] for item in shared}
    groups: dict[str, dict[str, list[str]]] = defaultdict(lambda: defaultdict(list))
    for item in shared:
        for dimension, value in items_a[item][1].items():
            groups[dimension][value].append(item)
    slices = {
        dimension: [_slice(value, ids, scores_a, scores_b) for value, ids in sorted(values.items())]
        for dimension, values in groups.items()
    }
    return Comparison(
        kind=kind,
        metric=metric,
        label_a=label_a,
        label_b=label_b,
        only_in_a=len(items_a) - len(shared),
        only_in_b=len(items_b) - len(shared),
        warnings=_warnings(kind, a, b),
        overall=_slice("all", shared, scores_a, scores_b),
        slices=slices,
        learning=learning_gain(a, b, metric) if kind == "tasks" else None,
    )


def format_comparison(
    result: Comparison,
) -> str:
    """Render a comparison as a plain-text table."""
    lines = [f"{result.kind} on {result.metric}: B = {result.label_b}, A = {result.label_a}"]
    lines += [f"WARNING: {warning}" for warning in result.warnings]
    if result.only_in_a or result.only_in_b:
        lines.append(
            f"Unpaired items left out: {result.only_in_a} only in A, {result.only_in_b} only in B"
        )
    header = f"{'slice':<34}{'n':>5}{'A':>8}{'B':>8}{'B - A':>9}  {'95% interval':<18}{'B wins':>7}{'A wins':>7}"
    lines += ["", header]

    def row(item: SliceComparison, indent: str = "") -> str:
        interval = f"[{item.ci_low:+.3f}, {item.ci_high:+.3f}]"
        return (
            f"{indent + item.name:<34}{item.n:>5}{item.mean_a:>8.3f}{item.mean_b:>8.3f}"
            f"{item.difference:>+9.3f}  {interval:<18}{item.wins_b:>7}{item.wins_a:>7}"
        )

    lines.append(row(result.overall))
    for dimension, items in result.slices.items():
        lines.append(f"{dimension}:")
        lines += [row(item, "  ") for item in items]
    if result.learning is not None:
        lines += [
            "learning, repeated goals paired by goal (A = B's gain in the first round, "
            "B = in the last; B wins = the gain grew):",
            row(result.learning, "  "),
        ]
    return "\n".join(lines)


def run_label(
    path: Path,
) -> str:
    """Name a run by its folder for a report inside a run folder, else by its file name."""
    return path.parent.name if path.name in RUN_REPORT_NAMES else path.stem


def _with_clean_completion(
    a: dict[str, Any],
    b: dict[str, Any],
    corpus_path: Path | None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Add clean completion to task reports filed before it existed."""
    from brain_eval.build_corpus import CORPUS_FILE
    from brain_eval.clean_completion import add_clean_completion
    from brain_eval.fake_servers import load_corpus

    corpus = load_corpus(corpus_path or CORPUS_FILE)
    return add_clean_completion(a, corpus), add_clean_completion(b, corpus)


def _load_runs(
    paths: list[Path],
) -> dict[str, Any]:
    """Read one report, or merge several task runs of the same arm."""
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    if len(reports) == 1:
        return reports[0]
    for path, report in zip(paths[1:], reports[1:], strict=True):
        for warning in _warnings("tasks", reports[0], report):
            logger.warning(f"{run_label(path)} against {run_label(paths[0])}: {warning}")
    return merge_task_reports(reports)


def _runs_label(
    paths: list[Path],
) -> str:
    first = run_label(paths[0])
    return first if len(paths) == 1 else f"{first} and {len(paths) - 1} more"


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compare two eval reports item by item, with a paired 95% interval.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  uv run python scripts/brain_eval/compare_runs.py baseline.json candidate.json
  uv run python scripts/brain_eval/compare_runs.py base.json new.json --metric hit_at_1 --json
  # Three runs per arm: each task's mean over its arm's runs is paired
  uv run python scripts/brain_eval/compare_runs.py b1.json c1.json --also-a b2.json \
      --also-a b3.json --also-b c2.json --also-b c3.json
""",
    )
    parser.add_argument("baseline", type=Path, help="Report for run A, the baseline")
    parser.add_argument("candidate", type=Path, help="Report for run B, compared against A")
    parser.add_argument(
        "--also-a",
        type=Path,
        action="append",
        default=[],
        help="Another task run of arm A; each task's score becomes its mean over A's runs",
    )
    parser.add_argument(
        "--also-b",
        type=Path,
        action="append",
        default=[],
        help="Another task run of arm B; each task's score becomes its mean over B's runs",
    )
    parser.add_argument(
        "--metric",
        default=None,
        help=f"Score to compare: {', '.join(TASK_METRICS)} for tasks (default), "
        f"{', '.join(RETRIEVAL_METRICS)} for retrieval (default ndcg)",
    )
    parser.add_argument(
        "--corpus",
        type=Path,
        default=None,
        help="Corpus for clean_completed when a report does not carry it (default: the core corpus)",
    )
    parser.add_argument("--json", action="store_true", help="Print JSON instead of a table")
    return parser.parse_args()


def main() -> int:
    """Load both reports, compare them, print the result; return the exit code."""
    args = _parse_args()
    try:
        a = _load_runs([args.baseline, *args.also_a])
        b = _load_runs([args.candidate, *args.also_b])
        if args.metric == "clean_completed":
            a, b = _with_clean_completion(a, b, args.corpus)
        result = compare(
            a,
            b,
            args.metric,
            _runs_label([args.baseline, *args.also_a]),
            _runs_label([args.candidate, *args.also_b]),
        )
    except (OSError, json.JSONDecodeError, CompareError) as error:
        logger.error(str(error))
        return 1
    print(result.model_dump_json(indent=2) if args.json else format_comparison(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())

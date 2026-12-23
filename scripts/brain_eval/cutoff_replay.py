#!/usr/bin/env python3
"""Replay agent runs through memory with the old and the new use-case cut-off.

Old: every past search whose use case scores at least 0.3 counts. New: only those scoring
at least ``USE_CASE_SHARE_OF_BEST`` of the closest one, and never below a lowest score.
Both use the registry's own functions and the use cases the agents wrote.

For each run and caller, memory holds the earlier rounds' searches, each with every tool its
task called. Round 3 is reported: goals the caller repeats, and goals held out as new.

The rule for this check, written before it was scored: the new cut-off goes in unless it
clearly recalls fewer expected tools on repeated goals, or clearly adds more wrong tools on
held-out goals (the 95% paired bootstrap interval excludes zero). The new cut-off with a lowest
score of 0.2 failed it; the one with 0.3 was added after seeing that.

Example usage:
    uv run python scripts/brain_eval/cutoff_replay.py <b-1>/tasks.json <b-2>/tasks.json \\
        --model <all-MiniLM-L6-v2 folder> --output result.json
"""

import argparse
import json
import logging
import random
import sys
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
for _path in (str(_SCRIPTS_DIR), str(_SCRIPTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from brain_eval.use_case_replay import (  # noqa: E402
    REPORT_ROUND,
    Result,
    _load_tasks,
    measure,
)
from registry.brain.constants import OUTCOME_SUCCEEDED  # noqa: E402
from registry.brain.memory import (  # noqa: E402
    use_case_cutoff,
    use_case_scores,
    use_case_terms,
    worked_before_scored,
)
from registry.brain.schemas import SearchRecord, ToolRef  # noqa: E402

logger = logging.getLogger(__name__)

OLD_CUTOFF: float = 0.3
# Each rule's lowest cut-off, and whether the cut-off follows the best match above it.
RULES: dict[str, tuple[float, bool]] = {
    "old": (OLD_CUTOFF, False),
    "new, lowest 0.2": (0.2, True),
    "new, lowest 0.3": (OLD_CUTOFF, True),
}
MAX_TOOLS: int = 8
RESAMPLES: int = 10_000
SEED: int = 20261223
WHEN: datetime = datetime(2026, 12, 1, tzinfo=UTC)


def _use_cases(
    task: dict[str, Any],
) -> list[str]:
    """Return the distinct use cases the agent wrote for one task."""
    return list(dict.fromkeys(s["use_case"] for s in task["search_details"] if s["use_case"]))


def _records(
    task: dict[str, Any],
    vectors: dict[str, list[float]],
) -> list[SearchRecord]:
    """Return one past search per search of a finished task, with the tools the task called."""
    used = [ToolRef(route=f"/{t.split('/')[0]}", tool=t.split("/", 1)[1]) for t in task["called"]]
    return [
        SearchRecord(
            search_id=f"{task['task_id']}-{number}",
            caller=str(task["caller"]),
            created_at=WHEN,
            vector=[],
            use_case_vector=vectors[search["use_case"]],
            use_case_terms=use_case_terms(search["use_case"]),
            used=used,
            outcome=OUTCOME_SUCCEEDED,
        )
        for number, search in enumerate(task["search_details"])
        if used and search["use_case"]
    ]


def _recall(
    task: dict[str, Any],
    past: list[SearchRecord],
    vectors: dict[str, list[float]],
    rule: str,
) -> list[str]:
    """Return the tools memory lists over all of a task's searches."""
    added: list[str] = []
    for text in _use_cases(task):
        scores = use_case_scores(past, vectors[text], use_case_terms(text))
        lowest, follows = RULES[rule]
        cutoff = use_case_cutoff(past, scores, lowest) if follows else lowest
        entry = worked_before_scored(past, scores, cutoff, 1, MAX_TOOLS)
        added += [f"{t.route[1:]}/{t.tool}" for t in entry.tools] if entry else []
    return list(dict.fromkeys(added))


def replay(
    runs: list[list[dict[str, Any]]],
    vectors: dict[str, list[float]],
    rule: str,
) -> dict[str, list[Result]]:
    """Return what memory adds to each round 3 task, repeated and held-out goals apart."""
    out: dict[str, list[Result]] = defaultdict(list)
    for tasks in runs:
        past: dict[int, list[SearchRecord]] = defaultdict(list)
        for task in tasks:
            if task["round"] < REPORT_ROUND:
                past[task["caller"]] += _records(task, vectors)
        for task in tasks:
            if task["round"] == REPORT_ROUND:
                added = _recall(task, past[task["caller"]], vectors, rule)
                group = "held-out" if task.get("held_out") else "repeated"
                out[group].append((added, task["expected_tools"], task["missing"]))
    return out


def _paired(
    old: list[Result],
    new: list[Result],
) -> dict[str, list[float]]:
    """Return the new rule's mean change per task, with a 95% bootstrap interval."""

    def values(
        result: Result,
    ) -> dict[str, float]:
        added, expected, missing = set(result[0]), set(result[1]), set(result[2])
        return {
            "coverage": len(added & expected) / len(expected),
            "wrong": float(len(added - expected)),
            "rescued": float(len(added & missing)),
        }

    rng = random.Random(SEED)  # nosec B311 - reproducible resampling, not cryptography
    pairs = [(values(a), values(b)) for a, b in zip(old, new, strict=True)]
    out = {}
    for name in ("coverage", "wrong", "rescued"):
        gains = [b[name] - a[name] for a, b in pairs]
        means = sorted(sum(rng.choices(gains, k=len(gains))) / len(gains) for _ in range(RESAMPLES))
        interval = [means[int(0.025 * RESAMPLES)], means[int(0.975 * RESAMPLES)]]
        out[name] = [round(x, 3) for x in [sum(gains) / len(gains), *interval]]
    return out


def main() -> int:
    """Embed the use cases, replay both rules and write the comparison."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("reports", nargs="+", help="tasks.json of --rounds runs with use cases")
    parser.add_argument("--model", required=True, help="Folder of the registry's embedding model")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    from sentence_transformers import SentenceTransformer

    runs = _load_tasks(args.reports)
    texts = sorted({text for tasks in runs for task in tasks for text in _use_cases(task)})
    encoded = SentenceTransformer(args.model).encode(texts, normalize_embeddings=True)
    vectors = {text: row.tolist() for text, row in zip(texts, encoded, strict=True)}
    results = {rule: replay(runs, vectors, rule) for rule in RULES}
    report: dict[str, Any] = {"reports": args.reports, "use_cases": len(texts)}
    for group in ("repeated", "held-out"):
        old = results["old"][group]
        report[group] = {rule: measure(found[group]) for rule, found in results.items()}
        report[group]["change from old"] = {
            rule: _paired(old, found[group]) for rule, found in results.items() if rule != "old"
        }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    logger.info(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Score EnterpriseOps-Gym runs by setup, from the records gym_service.py writes.

Usage:
    uv run python scripts/graph/gym_score.py RUNS.jsonl
"""

import argparse
import json
import logging
from collections import defaultdict
from pathlib import Path
from statistics import mean

from gym_build import GYM_DIR

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)


def _failed(call: dict) -> bool:
    """Return whether a call failed. The customer service server reports errors as plain replies."""
    return bool(call.get("error")) or str(call.get("reply")).lstrip().startswith('{"error"')


def _score_run(run: dict, task: dict) -> dict:
    """Return one run's numbers. Repeated checks count once."""
    checks = {}
    for verifier, check in zip(task["verifiers"], run["checks"], strict=True):
        checks[verifier["validation_config"]["query"].strip()] = check["passed"]
    calls = [event for event in run["events"] if event["kind"] == "call"]
    own = f"gym-{run['domain']}/"
    used = {c["text"].removeprefix(own) for c in calls if c["text"].startswith(own)}
    needed = set(task["selected_tools"])
    return {
        "passed": run["passed"],
        "checks passed": mean(checks.values()),
        "needed tools called": len(used & needed) / len(needed),
        "calls to a wrong system": sum(not c["text"].startswith(own) for c in calls),
        "tools called without being shown": sum(not c.get("seen") for c in calls),
        "failed calls": sum(_failed(c) for c in calls),
        "searches": sum(event["kind"] == "search" for event in run["events"]),
        "skills read": sum(event["kind"] == "skill" for event in run["events"]),
        "steps": len(run["events"]),
        "seconds": run["seconds"],
        "no answer": run["answer"] is None,
    }


def main() -> None:
    """Print the mean of every measure for each setup, then the passes for each task."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=Path)
    args = parser.parse_args()
    tasks = json.loads((GYM_DIR / "tasks" / "tasks.json").read_text(encoding="utf-8"))
    by_id = {task["task_id"]: task for task in tasks}
    scores: dict[str, list[dict]] = defaultdict(list)
    grid: dict[str, dict[str, str]] = defaultdict(dict)
    for line in args.runs.read_text(encoding="utf-8").splitlines():
        run = json.loads(line)
        score = _score_run(run, by_id[run["task"]])
        scores[run["setup"]].append(score)
        verdict = "pass" if score["passed"] else f"{score['checks passed']:.0%}"
        grid[f"{run['domain']} {run['task'][-8:]}"][run["setup"]] = verdict
    means = {
        setup: {"runs": len(rows)} | {k: round(mean(r[k] for r in rows), 2) for k in rows[0]}
        for setup, rows in scores.items()
    }
    logger.info(f"Means by setup:\n{json.dumps(means, indent=2)}")
    logger.info(f"By task:\n{json.dumps(grid, indent=2, sort_keys=True)}")


if __name__ == "__main__":
    main()

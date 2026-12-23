#!/usr/bin/env python3
"""Compare Context2Agent Bench's knowledge-graph design with its other designs, ticket by ticket.

Reads the published Skyway Air runs and runs no agent. The questions and the test are fixed in
eval_docs/kg-ontology-search/c2a-plan.md.

Example usage:
    uv run python scripts/graph/c2a_compare.py --data .scratchpad/c2a
"""

import argparse
import json
import logging
import random
import sys
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from statistics import mean

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.atlas_score import (  # noqa: E402
    _bootstrap,
    _sign_flip,
)

logger = logging.getLogger(__name__)

SEED: int = 0
STAGES: range = range(6)
GRAPH: str = "graph-query"
MAIN_RIVALS: tuple[str, ...] = ("wiki-terminal", "prompt-workflows", "wiki-index")
OTHERS: tuple[str, ...] = ("raw-terminal", "raw-index")
# Every ticket needs the rule on ticket categories, so it says nothing about a ticket.
CATEGORY_RULE: str = "R21"
NOT_STARTED: str = "agent never started"

Row = tuple[int, str]  # stage and ticket id
Cell = tuple[str, str, Row]  # design, building model, row


def _load_tickets(
    folder: Path,
) -> dict[Row, dict]:
    tickets = {}
    for stage in STAGES:
        path = folder / "stages" / str(stage) / "test.json"
        for ticket in json.loads(path.read_text(encoding="utf-8")):
            tickets[(stage, ticket["id"])] = ticket
    return tickets


def _load_results(
    folder: Path,
) -> dict[Cell, dict]:
    cells = {}
    lines = (folder / "data" / "skyway-air.jsonl").read_text(encoding="utf-8").splitlines()
    for run in map(json.loads, lines):
        for stage in STAGES:
            path = folder / "skyway-air" / run["id"] / "stages" / str(stage) / "results.json"
            for row in json.loads(path.read_text(encoding="utf-8")):
                key = (run["architecture"], run["builder"]["model"], (stage, row["id"]))
                cells[key] = {
                    "passed": row["passed"],
                    "lost": row["oursOnly"],
                    "crashed": row["verdict"] == NOT_STARTED,
                }
    return cells


def _groups(
    tickets: dict[Row, dict],
) -> dict[str, set[Row]]:
    several = {
        row
        for row, ticket in tickets.items()
        if len({rule["id"] for rule in ticket["rules"]} - {CATEGORY_RULE}) >= 3
    }
    changed = {row for row, t in tickets.items() if t["tags"]["group"] == "changed-rule"}
    return {
        "several rules": several,
        "changed rule": changed,
        "both": several & changed,
        "all": set(tickets),
    }


def _compare(
    cells: dict[Cell, dict],
    rows: set[Row],
    rival: str,
    skip: Callable[[dict], bool],
) -> dict:
    """Graph minus rival in points, with each ticket counted once."""
    by_ticket, by_model, passes = defaultdict(list), defaultdict(list), []
    for (design, model, row), ours in cells.items():
        if design != GRAPH or row not in rows:
            continue
        theirs = cells[(rival, model, row)]
        if skip(ours) or skip(theirs):
            continue
        diff = 100.0 * (ours["passed"] - theirs["passed"])
        by_ticket[row[1]].append(diff)
        by_model[model].append(diff)
        passes.append((ours["passed"], theirs["passed"]))
    diffs = [mean(values) for _, values in sorted(by_ticket.items())]
    low, high = _bootstrap(diffs, random.Random(SEED))
    return {
        "graph": 100 * mean(p[0] for p in passes),
        "rival": 100 * mean(p[1] for p in passes),
        "diff": mean(diffs),
        "low": low,
        "high": high,
        "p": _sign_flip(diffs, random.Random(SEED)),
        "models": {model.split("/")[-1]: mean(v) for model, v in sorted(by_model.items())},
    }


def _holm(
    results: list[dict],
) -> None:
    running = 0.0
    for rank, result in enumerate(sorted(results, key=lambda item: item["p"])):
        running = max(running, min(1.0, result["p"] * (len(results) - rank)))
        result["holm"] = running


def _verdict(
    result: dict,
) -> str:
    sign = 1 if result["diff"] > 0 else -1
    same_way = sum(sign * value > 0 for value in result["models"].values())
    clear = result["low"] > 0 or result["high"] < 0
    if clear and result["holm"] < 0.05 and abs(result["diff"]) >= 5 and same_way >= 5:
        return "graph wins" if sign > 0 else "graph loses"
    if result["low"] >= -5 and result["high"] <= 5:
        return "practical tie"
    return "not settled"


def _report(
    label: str,
    result: dict,
    verdict: str = "",
) -> None:
    models = " ".join(f"{name}={value:+.0f}" for name, value in result["models"].items())
    logger.info(
        f"{label}: graph {result['graph']:.1f}% vs {result['rival']:.1f}%, "
        f"{result['diff']:+.1f} [{result['low']:+.1f}, {result['high']:+.1f}] "
        f"p={result.get('holm', result['p']):.3f} {verdict} | {models}"
    )


def main() -> None:
    """Run the planned comparisons, then the extra ones that carry no claim."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Folder holding bench/ and runs/")
    args = parser.parse_args()
    groups = _groups(_load_tickets(args.data / "bench" / "skyway-air"))
    cells = _load_results(args.data / "runs")
    ways: dict[str, Callable[[dict], bool]] = {
        "PLANNED": lambda cell: cell["lost"],
        "LOST ROWS COUNTED AS FAILED": lambda cell: False,
        "WITHOUT AGENTS THAT NEVER STARTED": lambda cell: cell["lost"] or cell["crashed"],
    }
    for title, skip in ways.items():
        logger.info(f"\n{title}")
        planned = {
            (group, rival): _compare(cells, groups[group], rival, skip)
            for group in ("several rules", "changed rule")
            for rival in MAIN_RIVALS
        }
        _holm(list(planned.values()))
        for (group, rival), result in planned.items():
            _report(f"{group} vs {rival}", result, _verdict(result))
        logger.info("No claim made (p not corrected):")
        for group in groups:
            rivals = OTHERS if group in ("several rules", "changed rule") else MAIN_RIVALS + OTHERS
            for rival in rivals:
                _report(f"  {group} vs {rival}", _compare(cells, groups[group], rival, skip))


if __name__ == "__main__":
    main()

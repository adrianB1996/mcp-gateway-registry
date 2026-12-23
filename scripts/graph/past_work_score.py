#!/usr/bin/env python3
"""Score a finished comparison: the seven planned tests, then the figures with no claim.

Example usage:
    uv run python scripts/graph/past_work_score.py --results .scratchpad/toolret/final.json \\
        --measure full
"""

import argparse
import json
import logging
import random
import sys
from pathlib import Path

import numpy as np

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.atlas_score import _bootstrap, _sign_flip  # noqa: E402

logger = logging.getLogger(__name__)

SEED: int = 20261223
MARGIN: float = 0.03
MAIN_LEVEL: str = "5,000 jobs"
PLANNED: tuple[tuple[str, str], ...] = (
    ("skills graph", "skills list"),
    ("skills graph", "used-together counts"),
    ("memory", "skills list"),
    ("memory, then used-together counts", "memory"),
    ("memory, then skills list", "memory"),
    ("memory, then skills graph", "memory, then skills list"),
    ("memory, then skills graph", "memory, then used-together counts"),
)


def _score(
    result: dict,
    level: str,
    method: str,
    measure: str,
) -> float:
    """Return one question's score: every needed tool found, or the share found."""
    needed = set(result["needed"])
    share = len(needed & set(result[level][method])) / len(needed)
    return share if measure == "share" else float(share == 1)


def _verdict(
    test: dict,
) -> str:
    """Name the outcome by the plan's rules."""
    low, high = test["interval"]
    clear = (low > 0 or high < 0) and test["holm"] < 0.05
    if clear and abs(test["gain"]) >= MARGIN:
        return "clear win" if test["gain"] > 0 else "clear loss"
    if low >= -MARGIN and high <= MARGIN:
        return "practical tie"
    return "not settled"


def compare(
    results: list[dict],
    measure: str,
) -> list[dict]:
    """Run the planned comparisons with Holm correction over all of them."""
    tests = []
    for method, against in PLANNED:
        gains = [
            _score(r, MAIN_LEVEL, method, measure) - _score(r, MAIN_LEVEL, against, measure)
            for r in results
        ]
        rng = random.Random(SEED)  # nosec B311 - reproducible resampling, not cryptography
        interval = _bootstrap(gains, rng)
        p = _sign_flip(gains, rng)
        tests.append(
            {
                "method": method,
                "against": against,
                "gain": float(np.mean(gains)),
                "interval": interval,
                "p": p,
            }
        )
    running = 0.0
    for place, test in enumerate(sorted(tests, key=lambda t: t["p"])):
        running = max(running, min(1.0, test["p"] * (len(tests) - place)))
        test["holm"] = running
    for test in tests:
        test["verdict"] = _verdict(test)
    return tests


def _table(
    groups: dict[str, list[dict]],
    level: str,
    measure: str,
) -> None:
    """Log every method's mean score in each group of questions."""
    logger.info(f"{level} | " + " | ".join(f"{name} ({len(g)})" for name, g in groups.items()))
    for method in next(iter(groups.values()))[0][level]:
        cells = []
        for group in groups.values():
            has = [r for r in group if method in r[level]]
            mean = np.mean([_score(r, level, method, measure) for r in has]) if has else np.nan
            cells.append(f"{mean:.1%}")
        logger.info(f"  {method} | " + " | ".join(cells))


def main() -> None:
    """Load a run and log its scores."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, required=True)
    parser.add_argument("--measure", choices=("full", "share"), required=True)
    args = parser.parse_args()
    results = json.loads(args.results.read_text(encoding="utf-8"))
    main_set = [r for r in results if len(r["needed"]) > 1]
    if args.measure == "share":
        main_set = results
    groups = {"main": main_set}
    for name, wanted in (("covered", True), ("repeated", True)):
        groups[name] = [r for r in main_set if r[name] is wanted]
        groups[f"not {name}"] = [r for r in main_set if r[name] is not wanted]
    groups["one tool"] = [r for r in results if len(r["needed"]) == 1]
    groups = {name: group for name, group in groups.items() if group}
    levels = [key for key, value in results[0].items() if isinstance(value, dict)]
    for level in levels:
        _table(groups, level, args.measure)
    logger.info("Planned comparisons")
    for test in compare(main_set, args.measure):
        low, high = test["interval"]
        logger.info(
            f"  {test['method']} against {test['against']}: {test['gain'] * 100:+.1f} points, "
            f"{low * 100:+.1f} to {high * 100:+.1f}, p {test['holm']:.4f}: {test['verdict']}"
        )


if __name__ == "__main__":
    main()

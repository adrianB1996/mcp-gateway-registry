#!/usr/bin/env python3
"""Exploration, not a planned test: the MCP-Atlas check with settings chosen on MCP-Atlas.

The planned check used settings chosen on ToolRet. Here the test tasks are cut into two random
halves. Each half is searched with the settings that did best on the other half.

Example usage:
    uv run python scripts/graph/atlas_past_explore.py --output .scratchpad/atlas-past \\
        --model .scratchpad/graph/models/all-MiniLM-L6-v2 --registry ../pr1-rebase
"""

import argparse
import json
import logging
import random
import sys
from itertools import product
from pathlib import Path

import numpy as np

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.atlas_past_compare import _tools  # noqa: E402
from graph.atlas_search import ATLAS_DIR, MAX_QUERY_CHARS  # noqa: E402
from graph.past_work import place  # noqa: E402
from graph.past_work_score import _score, compare  # noqa: E402
from graph.toolret_ceiling import ToolSearch  # noqa: E402
from graph.toolret_compare import (  # noqa: E402
    MINIMUMS,
    PLACES,
    SHARED_PLACES,
    Learner,
    PastWork,
    read_skills,
)
from graph.toolret_data import embed  # noqa: E402

logger = logging.getLogger(__name__)

SEED: int = 20261223
LEVEL: str = "own settings"

Parts = list[tuple[str, float, int]]


def _learner(
    history: list[dict],
    search: ToolSearch,
    names: list[str],
    args: argparse.Namespace,
) -> Learner:
    """Teach every method from the history tasks, as the planned check does."""
    cache = args.output / "vectors"
    written = json.loads((args.output / "skills.json").read_text(encoding="utf-8"))
    skill_texts = [f"{skill['name']}: {skill['description']}" for skill in written]
    skill_vectors = embed(skill_texts, args.model, cache / "skills")
    skills = read_skills(written, skill_vectors, names, search.ids, search.vectors)
    texts = [task["prompt"][:MAX_QUERY_CHARS] for task in history]
    used = [list(dict.fromkeys(task["calls"])) for task in history]
    vectors = embed(texts, args.model, cache / "history")
    return Learner(PastWork(texts, vectors, used, skills, skill_vectors))


def _pick(
    rows: list[dict],
) -> dict[str, Parts]:
    """Choose each method's settings by the share of needed tools found, by the plan's rules."""

    def score(
        parts: Parts,
    ) -> float:
        shares = []
        for row in rows:
            tools = place(row["found"], [(row["lists"][name, low], n) for name, low, n in parts])
            shares.append(len(row["needed"] & set(tools)) / len(row["needed"]))
        return float(np.mean(shares))

    def best(
        options: list[Parts],
    ) -> Parts:
        return max(options, key=lambda p: (score(p), -sum(x[2] for x in p), p[0][1]))

    chosen = {
        name: best([[(name, low, n)] for low, n in product(lows, PLACES)])
        for name, lows in MINIMUMS.items()
    }
    memory_low = chosen["memory"][0][1]
    for name in [name for name in MINIMUMS if name != "memory"]:
        low = chosen[name][0][1]
        options = [
            [("memory", memory_low, m), (name, low, n)]
            for m, n in product(SHARED_PLACES, SHARED_PLACES)
        ]
        chosen[f"memory, then {name}"] = best(options)
    return chosen


def _search_all(
    args: argparse.Namespace,
) -> list[dict]:
    """Return each test task's search results and every method's tools at every minimum."""
    tools = _tools()
    tasks = json.loads((ATLAS_DIR / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    search = ToolSearch(tools, args.model, args.output / "vectors" / "tools")
    names = [tools[tool_id]["name"] for tool_id in search.ids]
    learner = _learner([t for t in tasks if t["split"] == "history"], search, names, args)
    test = [task for task in tasks if task["split"] == "test"]
    texts = [task["prompt"][:MAX_QUERY_CHARS] for task in test]
    vectors = embed(texts, args.model, args.output / "vectors" / "test")
    rows = []
    for task, text, vector in zip(test, texts, vectors, strict=True):
        found = search.top(text, vector)
        lists = learner.lists(text, vector, found, MINIMUMS)
        rows.append({"needed": set(task["gold"]), "found": found, "lists": lists})
    return rows


def _swap_halves(
    rows: list[dict],
) -> list[dict]:
    """Search each half with the settings chosen on the other half."""
    random.Random(SEED).shuffle(rows)  # nosec B311 - reproducible split, not cryptography
    halves = [rows[: len(rows) // 2], rows[len(rows) // 2 :]]
    results = []
    for half, other in (halves, halves[::-1]):
        chosen = _pick(other)
        logger.info(json.dumps(chosen))
        for row in half:
            out = {
                method: place(row["found"], [(row["lists"][name, low], n) for name, low, n in p])
                for method, p in chosen.items()
            }
            results.append({"needed": sorted(row["needed"]), LEVEL: out})
    return results


def main() -> None:
    """Search every test task, choose settings on the other half, and score both together."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, required=True, help="Folder of the planned check")
    parser.add_argument("--model", type=Path, required=True, help="Folder of the embedding model")
    parser.add_argument("--registry", type=Path, required=True, help="Improved search checkout")
    args = parser.parse_args()
    sys.path.insert(0, str(args.registry.resolve()))
    results = _swap_halves(_search_all(args))
    for method in results[0][LEVEL]:
        share = np.mean([_score(result, LEVEL, method, "share") for result in results])
        logger.info(f"  {method}: {share:.1%}")
    for test in compare(results, LEVEL, "share"):
        low, high = test["interval"]
        logger.info(
            f"  {test['method']} against {test['against']}: {test['gain'] * 100:+.1f} points, "
            f"{low * 100:+.1f} to {high * 100:+.1f}, p {test['holm']:.4f}"
        )


if __name__ == "__main__":
    main()

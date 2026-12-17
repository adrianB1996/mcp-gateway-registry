#!/usr/bin/env python3
"""Split MCP-Atlas into history and test halves, with each task's gold tools.

A task's gold tools are the distinct tools its reference trajectory calls, in
call order, mapped to the real registry's tool ids (``/atlas/<server>/<tool>``).
The prompt is kept exactly as written: it is the user's request, and the search
queries are made from it. The history half is the past use that skills and usage
links may learn from; the test half is scored once.

Usage:
    uv run python scripts/graph/atlas_tasks.py \\
        --atlas .scratchpad/graph/data/mcp-atlas/MCP-Atlas.parquet \\
        --snapshot .scratchpad/graph/snapshot-real.json \\
        --output .scratchpad/graph/atlas/tasks.json
"""

import argparse
import hashlib
import json
import logging
import random
import sys
from pathlib import Path

import polars as pl

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

SPLIT_SEED: int = 20261217
HISTORY_SIZE: int = 250
ATLAS_PREFIX: str = "/atlas/"


def atlas_tool_ids(
    snapshot: dict,
) -> dict[str, str]:
    """Map MCP-Atlas names ('github_search_code') to registry tool ids."""
    ids = {}
    for server in snapshot["servers"]:
        if not server["id"].startswith(ATLAS_PREFIX):
            continue
        short = server["id"][len(ATLAS_PREFIX) :]
        for tool in server["tools"]:
            ids[f"{short}_{tool['name']}"] = tool["id"]
    return ids


def _messages(
    trajectory: object,
) -> list[dict]:
    if isinstance(trajectory, str):
        trajectory = json.loads(trajectory)
    return [json.loads(m) if isinstance(m, str) else m for m in trajectory]


def gold_calls(
    trajectory: object,
) -> list[str]:
    """Return the tool names a trajectory calls, in order, repeats kept."""
    calls = []
    for message in _messages(trajectory):
        for call in message.get("tool_calls") or []:
            calls.append(call["function"]["name"])
    return calls


def build_tasks(
    atlas_path: Path,
    snapshot: dict,
) -> list[dict]:
    """Return every task with its prompt, call sequence, gold tools and split."""
    ids = atlas_tool_ids(snapshot)
    tasks = []
    for row in pl.read_parquet(atlas_path).iter_rows(named=True):
        calls = [ids[name] for name in gold_calls(row["TRAJECTORY"])]
        tasks.append(
            {
                "id": row["TASK"],
                "prompt": row["PROMPT"],
                "calls": calls,
                "gold": list(dict.fromkeys(calls)),
            }
        )
    order = sorted(tasks, key=lambda task: task["id"])
    random.Random(SPLIT_SEED).shuffle(order)  # nosec B311 - reproducible split, not security
    history = {task["id"] for task in order[:HISTORY_SIZE]}
    for task in tasks:
        task["split"] = "history" if task["id"] in history else "test"
    return tasks


def main() -> int:
    """Write the split task file and log its hash."""
    parser = argparse.ArgumentParser(
        description="Split MCP-Atlas into history and test halves",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--atlas", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    tasks = build_tasks(args.atlas, snapshot)
    text = json.dumps({"seed": SPLIT_SEED, "tasks": tasks}, indent=1, sort_keys=True)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text + "\n", encoding="utf-8")
    test = sum(task["split"] == "test" for task in tasks)
    digest = hashlib.sha256((text + "\n").encode("utf-8")).hexdigest()
    logger.info(
        f"Wrote {len(tasks)} tasks ({len(tasks) - test} history, {test} test), sha256 {digest}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

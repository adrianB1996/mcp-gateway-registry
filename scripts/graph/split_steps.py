#!/usr/bin/env python3
"""Split each MCP-Atlas request into the steps an assistant would search for.

SING's agent breaks a task into subtasks and searches once per subtask. Here a
local model does the split from the user's request alone: it sees no tool, server
or skill names, and writes each step in plain words, as the user might ask it.
Both searches receive exactly these steps, so the split helps or hurts both alike.

Usage:
    uv run python scripts/graph/split_steps.py \\
        --tasks .scratchpad/graph/atlas/tasks.json \\
        --output .scratchpad/graph/atlas/steps.json
"""

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from pydantic import BaseModel, Field

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.build_ontology import (  # noqa: E402
    DEFAULT_CACHE_DIR,
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_URL,
    OllamaClient,
    _extract,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

MAX_STEPS: int = 8
INSTRUCTIONS: str = """You help an assistant plan how to answer a user's request.
Split the request into the separate things the assistant must look up or do, in order.
Write each step as one short request in plain words, the way the user might ask it.
Keep the names, dates and places from the request. Do not name any app, website, tool or service
unless the user named it. One step per lookup or calculation; 1 to 8 steps."""


class Steps(BaseModel):
    """A request split into steps."""

    steps: list[str] = Field(min_length=1, max_length=MAX_STEPS)


def main() -> int:
    """Split every request (both halves) and write the steps by task id."""
    parser = argparse.ArgumentParser(
        description="Split MCP-Atlas requests into search steps",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--tasks", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    args = parser.parse_args()

    tasks = json.loads(args.tasks.read_text(encoding="utf-8"))["tasks"]
    client = OllamaClient(args.model, os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL))
    start = time.time()
    steps = {}
    for index, task in enumerate(tasks, start=1):
        reply, stats = _extract(
            client, args.cache_dir, "steps", INSTRUCTIONS, task["prompt"], Steps
        )
        steps[task["id"]] = reply.steps
        if index % 50 == 0:
            logger.info(f"[{index}/{len(tasks)}] {stats}")
    args.output.write_text(json.dumps(steps, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    counts = sorted(len(s) for s in steps.values())
    logger.info(
        f"Wrote steps for {len(steps)} tasks in {time.time() - start:.0f} s; "
        f"steps per task median {counts[len(counts) // 2]}, max {counts[-1]}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

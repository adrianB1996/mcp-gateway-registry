#!/usr/bin/env python3
"""Judge MCP-Atlas agent answers against each task's claims with a local model.

MCP-Atlas's rule: each claim is fulfilled (1), partly fulfilled (0.5) or not
fulfilled (0); a task's coverage is the mean, and it passes at 0.75 or more. The
judge sees one claim and the answer, never the arm or the agent's model. An empty
answer scores 0 without a judge call.

Usage:
    uv run python scripts/graph/atlas_judge.py --judge qwen3:14b \\
        --answers .scratchpad/graph/atlas/agent/pilot.jsonl \\
        --output .scratchpad/graph/atlas/agent/pilot-judged.jsonl
"""

import argparse
import ast
import json
import logging
import sys
import time
from pathlib import Path

import httpx
import polars as pl

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.atlas_agent import ATLAS_PARQUET  # noqa: E402
from graph.atlas_search import ATLAS_DIR  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

PASS_COVERAGE: float = 0.75
SCORES: dict[str, float] = {"fulfilled": 1.0, "partially_fulfilled": 0.5, "not_fulfilled": 0.0}
MAX_ANSWER_CHARS: int = 8000
NUM_CTX: int = 16384
REQUEST_TIMEOUT_SECONDS: float = 600.0
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
JUDGE_INSTRUCTIONS: str = (
    "You check whether an assistant's answer states a claim. The claim is a fact that "
    "a correct answer must contain. Label it:\n"
    "- fulfilled: the answer states the claim completely and correctly, with its key details.\n"
    "- partially_fulfilled: the answer states part of the claim, or states it with a "
    "missing detail or a minor error.\n"
    "- not_fulfilled: the answer does not state the claim, contradicts it, or says it "
    "could not find the information.\n"
    "Numbers within 5% of the claimed value count as matching. Judge only what the "
    "answer says, not your own knowledge."
)
SCHEMA: dict = {
    "type": "object",
    "properties": {
        "reason": {"type": "string"},
        "label": {"type": "string", "enum": list(SCORES)},
    },
    "required": ["reason", "label"],
}


def parse_claims(raw: str) -> list[str]:
    """Parse a GTFA_CLAIMS cell, a Python list literal that may hold raw newlines."""
    try:
        return list(ast.literal_eval(raw))
    except (SyntaxError, ValueError):
        return list(ast.literal_eval(raw.replace("\r", "\\r").replace("\n", "\\n")))


def _judge_claim(
    http: httpx.Client,
    model: str,
    claim: str,
    answer: str,
) -> dict:
    response = http.post(
        "/api/chat",
        json={
            "model": model,
            "stream": False,
            "think": False,
            "format": SCHEMA,
            "options": {"temperature": 0, "seed": 0, "num_ctx": NUM_CTX},
            "messages": [
                {"role": "system", "content": JUDGE_INSTRUCTIONS},
                {"role": "user", "content": f"Claim: {claim}\n\nAnswer:\n{answer}"},
            ],
        },
    )
    response.raise_for_status()
    try:
        reply = json.loads(response.json()["message"]["content"])
    except (json.JSONDecodeError, KeyError):
        return {"label": "not_fulfilled", "reason": "unreadable judge reply"}
    if reply.get("label") not in SCORES:
        reply["label"] = "not_fulfilled"
    return reply


def judge_row(
    http: httpx.Client,
    model: str,
    row: dict,
    claims: list[str],
    gold: list[str],
) -> dict:
    """Return the judged record for one agent run."""
    answer = (row.get("answer") or "").strip()[:MAX_ANSWER_CHARS]
    labels = []
    for claim in claims:
        if not answer:
            labels.append({"label": "not_fulfilled", "reason": "empty answer"})
        else:
            labels.append(_judge_claim(http, model, claim, answer))
    coverage = round(sum(SCORES[x["label"]] for x in labels) / len(claims), 3)
    return {
        "task": row["task"],
        "arm": row["arm"],
        "model": row["model"],
        "run": row["run"],
        "judge": model,
        "coverage": coverage,
        "passed": coverage >= PASS_COVERAGE,
        "all_gold_called": set(gold) <= set(row["calls"]),
        "labels": labels,
    }


def _key(row: dict) -> tuple[str, str, str, int]:
    return (row["task"], row["arm"], row["model"], row["run"])


def main() -> int:
    """Judge every answer not judged yet."""
    parser = argparse.ArgumentParser(
        description="Judge MCP-Atlas answers against their claims",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--judge", required=True)
    parser.add_argument("--answers", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", help="Only judge runs by this agent model")
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    args = parser.parse_args()

    rows = [json.loads(line) for line in args.answers.read_text(encoding="utf-8").splitlines()]
    if args.model:
        rows = [row for row in rows if row["model"] == args.model]
    done = set()
    if args.output.exists():
        done = {_key(json.loads(x)) for x in args.output.read_text(encoding="utf-8").splitlines()}
    claims = {
        r["TASK"]: parse_claims(r["GTFA_CLAIMS"])
        for r in pl.read_parquet(ATLAS_PARQUET).iter_rows(named=True)
    }
    tasks = json.loads((ATLAS_DIR / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    gold = {task["id"]: task["gold"] for task in tasks}
    http = httpx.Client(base_url=args.ollama_url, timeout=REQUEST_TIMEOUT_SECONDS)
    start = time.time()
    todo = [row for row in rows if _key(row) not in done]
    logger.info(f"Judging {len(todo)} answers with {args.judge}")
    for index, row in enumerate(todo, start=1):
        judged = judge_row(http, args.judge, row, claims[row["task"]], gold[row["task"]])
        with args.output.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(judged) + "\n")
        if index % 10 == 0:
            logger.info(f"[{index}/{len(todo)}]")
    logger.info(f"Finished in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

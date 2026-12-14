#!/usr/bin/env python3
"""Score an extraction of the core corpus against what the corpus knows.

The builder never sees these answers: each tool's read-only flag, and the tools
each skill really uses. Scores:

- effect accuracy: reads or writes, against the read-only flag;
- skill-to-tool recall@5 and @10: for each skill, the named domain tools ranked
  by the closest pair of extracted actions (label vectors from Ollama).

Usage:
    uv run python scripts/graph/score_extraction.py \\
        --corpus tests/fixtures/brain_eval/corpus.json \\
        --extraction .scratchpad/graph/extraction-core-gemma4-12b-v2.json
"""

import argparse
import json
import logging
import math
import os
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.merge_labels import embed_labels  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

EMBED_CACHE_FILE: Path = _REPO_ROOT / ".scratchpad" / "graph" / "label-vectors.json"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"


def _cosine(
    a: list[float],
    b: list[float],
) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    return dot / (math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b)))


def effect_accuracy(
    corpus: dict,
    extraction: dict,
) -> dict[str, float | int]:
    """Share of tools whose extracted effect matches the read-only flag."""
    right = total = 0
    for server in corpus["servers"]:
        found = extraction["servers"].get(server["id"])
        if not found:
            continue
        by_name = {tool["tool_name"]: tool for tool in found["tools"]}
        for tool in server["tools"]:
            truth = "reads" if tool["read_only"] else "writes"
            right += by_name[tool["name"]]["effect"] == truth
            total += 1
    return {"effect_accuracy": round(right / total, 3), "tools_scored": total}


def skill_tool_recall(
    corpus: dict,
    extraction: dict,
    vectors: dict[str, list[float]],
) -> dict[str, float | int]:
    """Recall@5 and @10 of each skill's true tools, ranked by action vectors."""
    tools: dict[str, list[list[float]]] = {}
    for server in corpus["servers"]:
        found = extraction["servers"].get(server["id"])
        if server.get("padding") or not found:
            continue
        by_name = {tool["tool_name"]: tool for tool in found["tools"]}
        for tool in server["tools"]:
            if not tool.get("generic"):
                tools[tool["id"]] = [vectors[a] for a in by_name[tool["name"]]["actions"]]
    pairs = hits5 = hits10 = 0
    for skill in corpus["skills"]:
        actions = [vectors[a] for a in extraction["skills"].get(skill["id"], {}).get("actions", [])]
        score = {
            tool_id: max((_cosine(a, b) for a in actions for b in tool_vectors), default=0.0)
            for tool_id, tool_vectors in tools.items()
        }
        order = sorted(score, key=lambda tool_id: -score[tool_id])
        gold = {tool_id for tool_id in skill["tools"] if tool_id in tools}
        pairs += len(gold)
        hits5 += len(gold & set(order[:5]))
        hits10 += len(gold & set(order[:10]))
    return {
        "recall_at_5": round(hits5 / pairs, 3),
        "recall_at_10": round(hits10 / pairs, 3),
        "pairs": pairs,
        "tools_ranked": len(tools),
    }


def _all_actions(
    extraction: dict,
) -> list[str]:
    labels = set()
    for server in extraction["servers"].values():
        for tool in server["tools"]:
            labels.update(tool["actions"])
    for skill in extraction["skills"].values():
        labels.update(skill["actions"])
    return sorted(labels)


def main() -> int:
    """Print the scores for one extraction."""
    parser = argparse.ArgumentParser(
        description="Score a core-corpus extraction",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--extraction", type=Path, required=True)
    args = parser.parse_args()
    corpus = json.loads(args.corpus.read_text(encoding="utf-8"))
    extraction = json.loads(args.extraction.read_text(encoding="utf-8"))
    vectors = embed_labels(
        _all_actions(extraction), EMBED_CACHE_FILE, os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL)
    )
    scores = {
        "model": extraction["model"],
        **extraction["summary"],
        **effect_accuracy(corpus, extraction),
        **skill_tool_recall(corpus, extraction, vectors),
    }
    print(json.dumps(scores, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

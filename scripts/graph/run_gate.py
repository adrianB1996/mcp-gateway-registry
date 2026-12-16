#!/usr/bin/env python3
"""Run the brain-eval lookups through graph search (the gate, step 3 of the plan).

Writes a report in the same format as ``scripts/brain_eval/run_retrieval.py``,
so ``scripts/brain_eval/compare_runs.py`` can pair it item by item with a
tool-level search report on the same corpus. No agent is involved: fixed
queries go straight to the search and are scored against known answers.

Usage:
    uv run python scripts/graph/run_gate.py \\
        --corpus tests/fixtures/brain_eval/corpus.json \\
        --snapshot .scratchpad/graph/snapshot-core.json \\
        --extraction .scratchpad/graph/extraction-core-gemma4-12b-v4.json \\
        --output .scratchpad/graph/gate-core-graph.json
"""

import argparse
import hashlib
import json
import logging
import os
import sys
import time
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from brain_eval.corpus import Corpus  # noqa: E402
from brain_eval.harness import run_retrieval  # noqa: E402

from graph.graph_search import (  # noqa: E402
    GraphSearch,
    GraphSearchClient,
)
from graph.load_graph import _merge_synonyms  # noqa: E402
from graph.merge_labels import embed_labels  # noqa: E402
from graph.snapshot import load_snapshot  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

EMBED_CACHE_FILE: Path = _REPO_ROOT / ".scratchpad" / "graph" / "text-vectors.json"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"


def main() -> int:
    """Run every lookup and collision query through graph search and write the report."""
    parser = argparse.ArgumentParser(
        description="Run the brain-eval lookups through graph search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--extraction", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--arm", default="graph")
    parser.add_argument("--no-merge", action="store_true", help="Skip the synonym merge")
    args = parser.parse_args()

    start = time.time()
    corpus_text = args.corpus.read_bytes()
    corpus = Corpus.model_validate_json(corpus_text)
    snapshot, snapshot_sha = load_snapshot(args.snapshot)
    extraction = json.loads(args.extraction.read_text(encoding="utf-8"))
    if extraction["snapshot_sha256"] != snapshot_sha:
        logger.error("The extraction was built from another snapshot")
        return 2
    if not args.no_merge:
        extraction, _ = _merge_synonyms(extraction)
    base_url = os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL)

    def embed(texts: list[str]) -> dict[str, list[float]]:
        return embed_labels(texts, EMBED_CACHE_FILE, base_url)

    search = GraphSearch(snapshot, extraction, embed)
    report = run_retrieval(
        GraphSearchClient(search),
        corpus,
        arm=args.arm,
        registry_url=f"offline graph search ({extraction['model']}, prompt v{extraction['prompt_version']})",
        corpus_sha256=hashlib.sha256(corpus_text).hexdigest(),
        skills_loaded=True,
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(report.model_dump_json(indent=2) + "\n", encoding="utf-8")
    summary = {name: cat.model_dump() for name, cat in report.categories.items()}
    logger.info(f"Categories:\n{json.dumps(summary, indent=2, default=str)}")
    logger.info(f"Ladder:\n{json.dumps(report.ladder, indent=2, default=str)}")
    logger.info(f"Wrote {args.output} in {time.time() - start:.1f} seconds")
    return 0


if __name__ == "__main__":
    sys.exit(main())

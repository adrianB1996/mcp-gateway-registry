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
from collections.abc import Callable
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
MINILM_CACHE_FILE: Path = _REPO_ROOT / ".scratchpad" / "graph" / "text-vectors-minilm.json"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
# The registry's own model, copied out of its image with docker cp, so both searches
# can embed with the same model (findings 8 and the tool search log's finding 68).
DEFAULT_MINILM_PATH: Path = _REPO_ROOT / ".scratchpad" / "graph" / "models" / "all-MiniLM-L6-v2"


def _minilm_embedder(
    model_path: Path,
    cache_file: Path,
) -> Callable[[list[str]], dict[str, list[float]]]:
    """Return an embed function over sentence-transformers, cached in a JSON file."""
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(str(model_path), device="cpu")
    cache: dict[str, list[float]] = {}
    if cache_file.exists():
        cache = json.loads(cache_file.read_text(encoding="utf-8"))

    def embed(texts: list[str]) -> dict[str, list[float]]:
        missing = [text for text in texts if text not in cache]
        if missing:
            vectors = model.encode(missing, batch_size=64, normalize_embeddings=True)
            cache.update(zip(missing, vectors.tolist(), strict=True))
            if len(missing) > 1:
                cache_file.write_text(json.dumps(cache), encoding="utf-8")
        return {text: cache[text] for text in texts}

    return embed


def _make_embed(
    args: argparse.Namespace,
) -> Callable[[list[str]], dict[str, list[float]]]:
    if args.embedder == "minilm":
        return _minilm_embedder(args.minilm_path, MINILM_CACHE_FILE)
    base_url = os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL)
    return lambda texts: embed_labels(texts, EMBED_CACHE_FILE, base_url)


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
    parser.add_argument(
        "--embedder",
        choices=["nomic", "minilm"],
        default="nomic",
        help="nomic-embed-text through Ollama, or the registry's all-MiniLM-L6-v2 (default: nomic)",
    )
    parser.add_argument("--minilm-path", type=Path, default=DEFAULT_MINILM_PATH)
    parser.add_argument(
        "--registered-skills",
        type=Path,
        default=None,
        help="A corpus whose skills are the ones registered in the registry; graph search "
        "ranks only those, so both searches choose among the same skills",
    )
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
    if args.registered_skills is not None:
        registered = Corpus.model_validate_json(args.registered_skills.read_bytes())
        keep = {skill.id for skill in registered.skills}
        snapshot.skills = [skill for skill in snapshot.skills if skill.id in keep]
        logger.info(f"Ranking the {len(snapshot.skills)} registered skills only")
    search = GraphSearch(snapshot, extraction, _make_embed(args))
    report = run_retrieval(
        GraphSearchClient(search),
        corpus,
        arm=args.arm,
        registry_url=f"offline graph search ({extraction['model']}, prompt v{extraction['prompt_version']}, {args.embedder})",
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

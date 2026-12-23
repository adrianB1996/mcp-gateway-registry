#!/usr/bin/env python3
"""Steps 1 and 2 of the ToolRet plan: coverage, and the most a graph of past use could add.

No skills are written and no model answers anything. The tool search is the registry's own
code, read from a checkout of the improved search branch.

Example usage:
    uv run python scripts/graph/toolret_ceiling.py --data .scratchpad/toolret \\
        --model .scratchpad/graph/models/all-MiniLM-L6-v2 --registry ../pr1-rebase
"""

import argparse
import logging
import re
import sys
import time
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path

import numpy as np

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.toolret_data import (  # noqa: E402
    Question,
    embed,
    far_from_test,
    load_questions,
    load_tools,
    load_training,
)

logger = logging.getLogger(__name__)

LIMIT: int = 10
KEPT_PLACES: int = 5

Links = dict[str, Counter]


class ToolSearch:
    """The registry's improved tool search, as it runs on DocumentDB.

    A tool may name its server under ``server``. ToolRet's tools have none.
    """

    def __init__(
        self,
        tools: dict[str, dict],
        model_dir: Path,
        cache: Path,
    ) -> None:
        # Imported here because the improved search lives in another checkout (--registry).
        from registry.core.config import settings
        from registry.repositories.documentdb import search_repository
        from registry.repositories.documentdb.tool_search import build_tool_documents

        self._code = search_repository
        self._pool = min(
            LIMIT * settings.vector_search_overrequest, settings.vector_search_ef_search // 2
        )
        # The registry does not index a tool without a name.
        tools = {tool_id: tool for tool_id, tool in tools.items() if tool["name"]}
        self.ids = list(tools)
        self._docs = []
        for tool_id, tool in tools.items():
            server = tool.get("server", {})
            doc = build_tool_documents(server.get("path", ""), server, [tool], True)[0]
            # Results leave out the id, so carry it in a returned field that no score reads.
            self._docs.append(doc | {"_id": tool_id, "ui_resource_uri": tool_id})
        texts = [doc["text_for_embedding"] for doc in self._docs]
        self.vectors = embed(texts, model_dir, cache)

    def top(
        self,
        text: str,
        vector: np.ndarray,
    ) -> list[str]:
        """Return the ids of the best tools for one question."""
        near = np.argpartition(-(self.vectors @ vector), self._pool)[: self._pool]
        docs = [self._docs[i] | {"embedding": self.vectors[i].tolist()} for i in near]
        tokens = self._code._tokenize_query(text)
        ranked = self._code._rank_tool_documents(docs, vector.tolist(), tokens, LIMIT)
        return [tool["ui_resource_uri"] for tool in ranked]


def _source(
    item_id: str,
) -> str:
    """Return the collection a question or tool id comes from."""
    return re.split(r"_query|_tool_", item_id)[0]


def _links(
    training: list[Question],
) -> Links:
    """Count how often each pair of tools was used for the same training question."""
    links: Links = defaultdict(Counter)
    for item in training:
        for a, b in combinations(sorted(item.tools), 2):
            links[a][b] += 1
            links[b][a] += 1
    return links


def _coverage(
    questions: list[Question],
    links: Links,
) -> None:
    """Report step 1: how many questions have two of their tools used together in training."""
    multi = [q for q in questions if len(q.tools) > 1]
    covered: Counter = Counter()
    totals: Counter = Counter()
    for question in multi:
        source = _source(question.id)
        totals[source] += 1
        covered[source] += any(b in links.get(a, {}) for a, b in combinations(question.tools, 2))
    share = sum(covered.values()) / len(multi)
    logger.info(f"Multi-tool questions: {len(multi)}, with two tools linked: {share:.1%}")
    for source, total in totals.most_common():
        if covered[source]:
            logger.info(f"  {source}: {covered[source]} of {total}")


def _link_overlap(
    links: Links,
    search: ToolSearch,
) -> None:
    """Report how many links join tools whose texts are already near neighbours."""
    place = {tool_id: i for i, tool_id in enumerate(search.ids)}
    pairs = joined = 0
    for tool_id, partners in links.items():
        if tool_id not in place:
            continue
        scores = search.vectors @ search.vectors[place[tool_id]]
        near = {search.ids[i] for i in np.argpartition(-scores, LIMIT + 1)[: LIMIT + 1]}
        pairs += len(partners)
        joined += len(near & partners.keys())
    logger.info(f"Links: {pairs // 2}. Partner among a tool's 10 nearest: {joined / pairs:.1%}")
    logger.info(f"Links per linked tool, median: {np.median([len(v) for v in links.values()]):.0f}")


def _fill_with_partners(
    found: list[str],
    links: Links,
) -> set[str]:
    """Give the last places to the tools most often used with the first ones."""
    first = found[:KEPT_PLACES]
    votes: Counter = Counter()
    for tool_id in first:
        votes.update(links.get(tool_id, {}))
    extra = [tool_id for tool_id, _ in votes.most_common() if tool_id not in first]
    return set(list(dict.fromkeys(first + extra + found[KEPT_PLACES:]))[:LIMIT])


def _ceiling(
    questions: list[Question],
    vectors: np.ndarray,
    search: ToolSearch,
    links: Links,
) -> None:
    """Report step 2 on the practice questions that need two or more tools."""
    full = perfect = simple = missed = reachable = count = 0
    started = time.time()
    for question, vector in zip(questions, vectors, strict=True):
        if not question.is_practice or len(question.tools) < 2:
            continue
        found = search.top(question.text, vector)
        near = set().union(*(links.get(tool_id, {}).keys() for tool_id in found))
        gone = question.tools - set(found)
        count += 1
        full += not gone
        perfect += gone <= near and len(question.tools) <= LIMIT
        simple += question.tools <= _fill_with_partners(found, links)
        missed += len(gone)
        reachable += len(gone & near)
    logger.info(f"Practice questions needing two or more tools: {count}")
    logger.info(f"Every needed tool in the top 10: {full / count:.1%}")
    logger.info(f"With perfect use of the links: {perfect / count:.1%}")
    logger.info(f"Last 5 places given to linked tools: {simple / count:.1%}")
    logger.info(f"Missed tools: {missed}, linked to a found one: {reachable / missed:.1%}")
    logger.info(f"Seconds per search: {(time.time() - started) / count:.3f}")


def main() -> None:
    """Load the data, drop repeats of the test, then run both checks."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, required=True, help="Folder holding ToolRet")
    parser.add_argument("--model", type=Path, required=True, help="Folder of the embedding model")
    parser.add_argument("--registry", type=Path, required=True, help="Improved search checkout")
    args = parser.parse_args()
    sys.path.insert(0, str(args.registry.resolve()))
    cache = args.data / "vectors"

    tools, ids = load_tools(args.data)
    questions = load_questions(args.data)
    training = load_training(args.data, ids)
    question_vectors = embed([q.text for q in questions], args.model, cache / "questions")
    training_vectors = embed([q.text for q in training], args.model, cache / "training")
    keep = far_from_test(training, training_vectors, questions, question_vectors)
    kept = [item for item, wanted in zip(training, keep, strict=True) if wanted]
    logger.info(f"Training questions: {len(training)}, kept after removing repeats: {len(kept)}")

    links = _links(kept)
    _coverage(questions, links)
    search = ToolSearch(tools, args.model, cache / "tools")
    _link_overlap(links, search)
    _ceiling(questions, question_vectors, search, links)
    logger.info("Not planned: only the collections that have training questions")
    sources = {_source(tool_id) for tool_id in links}
    chosen = [i for i, q in enumerate(questions) if _source(q.id) in sources]
    _ceiling([questions[i] for i in chosen], question_vectors[chosen], search, links)


if __name__ == "__main__":
    main()

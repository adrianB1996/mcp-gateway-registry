"""Four ways to turn past work into tools for a new request, as fixed in the ToolRet plan.

Each returns an ordered list of tool ids. ``place`` puts such lists into the 10 results next
to what the tool search found. Nothing here calls a model.
"""

import math
import random
import sys
from collections import Counter, defaultdict
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

import numpy as np
from scipy import sparse

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
for _path in (str(_SCRIPTS_DIR), str(_SCRIPTS_DIR.parent)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.atlas_search import personalized_pagerank  # noqa: E402
from registry.brain.constants import OUTCOME_SUCCEEDED  # noqa: E402
from registry.brain.memory import (  # noqa: E402
    use_case_terms,
    worked_before_scored,
)
from registry.brain.schemas import (  # noqa: E402
    SearchRecord,
    ToolRef,
)
from registry.graph.models import normalize_label  # noqa: E402

LIMIT: int = 10
SEEDS: int = 5
LONGEST_LIST: int = 20
MOST_SKILLS_PER_LABEL: int = 10
MESSY_SHARE: float = 0.2
WHEN: datetime = datetime(2026, 12, 1, tzinfo=UTC)

Links = dict[str, dict[str, float]]


class Memory:
    """The registry's ``worked_before``, over many past requests.

    The scores equal ``use_case_scores``, computed for all records at once. The tools are
    chosen by the registry's own ``worked_before_scored``.
    """

    def __init__(
        self,
        texts: list[str],
        vectors: np.ndarray,
        used: list[list[str]],
    ) -> None:
        self._vectors = vectors
        self._records = [
            SearchRecord(
                search_id=str(number),
                caller="team",
                created_at=WHEN,
                vector=[],
                used=[ToolRef(route="/", tool=tool_id) for tool_id in tools],
                outcome=OUTCOME_SUCCEEDED,
            )
            for number, tools in enumerate(used)
        ]
        self._columns: dict[str, int] = {}
        rows, columns, counts = [], [], []
        for row, text in enumerate(texts):
            for term, count in Counter(use_case_terms(text)).items():
                rows.append(row)
                columns.append(self._columns.setdefault(term, len(self._columns)))
                counts.append(float(count))
        shape = (len(texts), len(self._columns))
        self._terms = sparse.csc_matrix((counts, (rows, columns)), shape=shape)
        self._found_in = np.diff(self._terms.indptr)
        self._idf = np.log((2 + len(texts)) / (1 + self._found_in)) + 1.0
        self._squares = np.asarray(self._terms.power(2) @ self._idf**2).ravel()

    def scores(
        self,
        text: str,
        vector: np.ndarray,
    ) -> np.ndarray:
        """Return each past request's score against a new one."""
        total = len(self._records)
        dot, squares, own = np.zeros(total), self._squares.copy(), 0.0
        for term, count in Counter(use_case_terms(text)).items():
            column = self._columns.get(term)
            found_in = 0 if column is None else self._found_in[column]
            # The registry counts the new request itself when it weighs a word.
            idf = math.log((2 + total) / (2 + found_in)) + 1.0
            own += (count * idf) ** 2
            if column is None:
                continue
            part = slice(self._terms.indptr[column], self._terms.indptr[column + 1])
            rows, counts = self._terms.indices[part], self._terms.data[part]
            dot[rows] += count * counts * idf**2
            squares[rows] += counts**2 * (idf**2 - self._idf[column] ** 2)
        norms = np.sqrt(np.maximum(squares, 0) * own)
        words = np.divide(dot, norms, out=np.zeros(total), where=norms > 0)
        return (self._vectors @ vector + words) / 2

    def tools(
        self,
        scores: np.ndarray,
        minimum: float,
        most: int = LONGEST_LIST,
    ) -> list[str]:
        """Return the tools that worked for past requests scoring at least ``minimum``."""
        rows = np.flatnonzero(scores >= minimum)
        records = [self._records[row] for row in rows]
        entry = worked_before_scored(records, scores[rows].tolist(), minimum, 1, most)
        return [ref.tool for ref in entry.tools] if entry else []


class SkillShelf:
    """Skills found by meaning, as a list and as a graph."""

    def __init__(
        self,
        skills: list[dict],
        vectors: np.ndarray,
    ) -> None:
        self._skills = skills
        self._vectors = vectors
        self.links = _skill_links(skills)

    def nearest(
        self,
        vector: np.ndarray,
        minimum: float,
    ) -> list[int]:
        """Return the skills closest in meaning, best first."""
        scores = self._vectors @ vector
        best = np.argsort(-scores, kind="stable")[:LONGEST_LIST]
        return [int(number) for number in best if scores[number] >= minimum]

    def tools(
        self,
        nearest: list[int],
    ) -> list[str]:
        """Return the skills' tools, skill by skill."""
        tools = [tool for number in nearest for tool in self._skills[number]["tools"]]
        return list(dict.fromkeys(tools))[:LONGEST_LIST]

    def walk(
        self,
        found: list[str],
        nearest: list[int],
    ) -> list[str]:
        """Return the tools a graph walk reaches from the best results and skills."""
        seeds = {tool: 1 / rank for rank, tool in enumerate(found[:SEEDS], start=1)}
        seeds |= {_node(number): 1 / rank for rank, number in enumerate(nearest[:SEEDS], start=1)}
        ranks = personalized_pagerank(self.links, seeds)
        tools = [node for node in ranks if not node.startswith("skill:")]
        return sorted(tools, key=lambda tool: (-ranks[tool], tool))[:LONGEST_LIST]


def _node(
    number: int,
) -> str:
    return f"skill:{number}"


def _skill_links(
    skills: list[dict],
) -> Links:
    """Link skills to their tools, tools to the next tool, and skills that feed each other."""
    links: Links = defaultdict(dict)
    makers, takers = defaultdict(set), defaultdict(set)
    for number, skill in enumerate(skills):
        for tool in skill["tools"]:
            links[_node(number)][tool] = links[tool][_node(number)] = 1.0
        for tool, following in zip(skill["tools"], skill["tools"][1:], strict=False):
            links[tool][following] = 1.0
        for label in skill["outputs"]:
            makers[normalize_label(label)].add(number)
        for label in skill["inputs"]:
            takers[normalize_label(label)].add(number)
    for label in makers.keys() & takers.keys():
        if len(makers[label] | takers[label]) > MOST_SKILLS_PER_LABEL:
            continue
        for maker in makers[label]:
            for taker in takers[label] - {maker}:
                links[_node(maker)][_node(taker)] = 1.0
    return links


def used_together(
    used: list[list[str]],
) -> Links:
    """Count how often each pair of tools was used for the same past request."""
    links: Links = defaultdict(Counter)
    for tools in used:
        for a, b in combinations(tools, 2):
            links[a][b] += 1
            links[b][a] += 1
    return links


def partners(
    found: list[str],
    links: Links,
    minimum: int,
) -> list[str]:
    """Return the tools most often used together with the first results."""
    votes: Counter = Counter()
    for tool in found[:SEEDS]:
        votes.update({t: n for t, n in links.get(tool, {}).items() if n >= minimum})
    ranked = sorted(votes, key=lambda tool: (-votes[tool], tool))
    return [tool for tool in ranked if tool not in found[:SEEDS]][:LONGEST_LIST]


def place(
    found: list[str],
    learned: list[tuple[list[str], int]],
) -> list[str]:
    """Return 10 tools: the first results, each learned list's share, then more results."""
    chosen = found[: LIMIT - sum(places for _, places in learned)]
    for tools, places in learned:
        chosen = chosen + [tool for tool in tools if tool not in chosen][:places]
    return list(dict.fromkeys(chosen + found))[:LIMIT]


def swap_some_tools(
    lists: list[list[str]],
    neighbour: dict[str, str],
    seed: int,
) -> list[list[str]]:
    """Swap one tool for its nearest neighbour in a fixed share of the lists."""
    rng = random.Random(seed)  # nosec B311 - reproducible sampling, not cryptography
    chosen = set(rng.sample(range(len(lists)), round(MESSY_SHARE * len(lists))))
    messy = []
    for number, tools in enumerate(lists):
        tools = list(tools)
        if number in chosen and tools:
            spot = rng.randrange(len(tools))
            tools[spot] = neighbour[tools[spot]]
        messy.append(list(dict.fromkeys(tools)))
    return messy

"""Links between tools for the graph replay, and how they widen what search showed.

Each link kind is a way a registry could connect two tools before anyone uses
them, from metadata alone, plus one built from use for comparison:

- ``server``: tools on the same server.
- ``params``: tools that take a parameter with the same name, ignoring names many
  tools share (``query``, ``limit``, ``id``).
- ``words``: tools whose name and description share uncommon words, a cheap
  stand-in for an entity graph.
- ``entities``: tools that share a business entity a local model extracted from
  the tool's metadata (see ``replay_views.py``).
- ``skills``: tools a skill declares together, the best case for
  ``allowed_tools``. The corpus declares them for every skill; real skills
  seldom do, and the registry is not sent them.
- ``use``: the tools callers invoked in earlier runs of the same goal, a
  stand-in for Phase 2's memory with perfect goal matching.

``expand`` adds the best-linked tools to a search view, and ``score_task``
says whether every expected tool then appears and what the additions cost.
Everything here takes and returns plain data, so it needs no registry.
"""

import math
import re
from collections import defaultdict
from collections.abc import Iterable

from pydantic import BaseModel

# A name or word shared by more tools than this links too much to mean anything.
MAX_SHARED_TOOLS: int = 10
MIN_WORD_CHARS: int = 4
STOP_WORDS: frozenset[str] = frozenset(
    {
        "with",
        "from",
        "that",
        "this",
        "into",
        "each",
        "their",
        "them",
        "they",
        "when",
        "what",
        "which",
        "will",
        "your",
        "list",
        "get",
        "returns",
        "return",
        "given",
        "using",
        "used",
        "item",
        "items",
        "about",
        "also",
        "only",
        "more",
        "than",
        "have",
        "does",
        "every",
        "where",
        "were",
    }
)
LINK_KINDS: tuple[str, ...] = ("server", "params", "words", "entities", "skills", "use")

Links = dict[str, dict[str, float]]


class ToolInfo(BaseModel):
    """What a registry knows about one tool, keyed ``server/tool``."""

    id: str
    server: str
    text: str
    params: list[str]
    read_only: bool


class TaskScore(BaseModel):
    """Whether one task's views, widened by links, show every expected tool."""

    shown_before: bool
    shown_after: bool
    added: int
    added_expected: int
    added_writes: int
    queries: int


def _words(text: str) -> set[str]:
    tokens = re.findall(r"[a-z]+", text.lower().replace("_", " "))
    return {token for token in tokens if len(token) >= MIN_WORD_CHARS and token not in STOP_WORDS}


def _link_by_shared(
    labels: dict[str, set[str]],
) -> Links:
    """Link tools that share a label, weighted by how rare the label is."""
    holders: dict[str, set[str]] = defaultdict(set)
    for tool_id, tool_labels in labels.items():
        for label in tool_labels:
            holders[label].add(tool_id)
    total = max(len(labels), 1)
    links: Links = defaultdict(dict)
    for label, tools in holders.items():
        if len(tools) < 2 or len(tools) > MAX_SHARED_TOOLS:
            continue
        weight = math.log(total / len(tools))
        for first in tools:
            for second in tools - {first}:
                links[first][second] = links[first].get(second, 0.0) + weight
    return dict(links)


def _link_groups(
    groups: Iterable[Iterable[str]],
) -> Links:
    """Link every pair of tools inside each group, one point per shared group."""
    links: Links = defaultdict(dict)
    for group in groups:
        members = set(group)
        for first in members:
            for second in members - {first}:
                links[first][second] = links[first].get(second, 0.0) + 1.0
    return dict(links)


def build_links(
    kind: str,
    tools: list[ToolInfo],
    skill_tools: list[list[str]] | None = None,
    entities: dict[str, list[str]] | None = None,
) -> Links:
    """Build one kind of link between tools.

    Args:
        kind: One of ``LINK_KINDS``.
        tools: Every tool the registry holds.
        skill_tools: For ``skills``, the tools each skill declares.
        entities: For ``entities``, the entities extracted for each tool.

    ``use`` links come from goals, not tools, so ``expand_by_goal`` handles them.

    Returns:
        For each tool, the tools linked to it and the link's weight.

    Raises:
        ValueError: The kind is unknown, or its input is missing.
    """
    if kind == "server":
        by_server: dict[str, list[str]] = defaultdict(list)
        for tool in tools:
            by_server[tool.server].append(tool.id)
        return _link_groups(by_server.values())
    if kind == "params":
        return _link_by_shared({tool.id: set(tool.params) for tool in tools})
    if kind == "words":
        return _link_by_shared({tool.id: _words(tool.text) for tool in tools})
    if kind == "entities":
        if entities is None:
            raise ValueError("entities links need the extracted entities")
        normalised = {
            tool.id: {entity.strip().lower() for entity in entities.get(tool.id, [])}
            for tool in tools
        }
        return _link_by_shared(normalised)
    if kind == "skills":
        if skill_tools is None:
            raise ValueError("skills links need each skill's declared tools")
        return _link_groups(skill_tools)
    raise ValueError(f"Unknown link kind '{kind}'; expected one of {LINK_KINDS[:-1]}")


def link_groups(
    groups: Iterable[Iterable[str]],
) -> Links:
    """Link the tools inside each group, such as the tools one search's chain led to."""
    return _link_groups(groups)


def link_scores(
    view: list[str],
    links: Links,
) -> dict[str, float]:
    """Score every tool linked to a search view and not already in it.

    A seed's links count more the higher it ranked in the view, so the first
    result's neighbours lead.
    """
    scores: dict[str, float] = defaultdict(float)
    shown = set(view)
    for rank, seed in enumerate(view):
        for neighbour, weight in links.get(seed, {}).items():
            if neighbour not in shown:
                scores[neighbour] += weight / (rank + 1)
    return dict(scores)


def _top(
    scores: dict[str, float],
    limit: int,
) -> list[str]:
    """The ``limit`` best-scored tools; ties go by tool id, so the result is stable."""
    return sorted(scores, key=lambda tool_id: (-scores[tool_id], tool_id))[:limit]


def expand(
    view: list[str],
    links: Links,
    limit: int,
) -> list[str]:
    """Return up to ``limit`` tools linked to a search view, best first."""
    return _top(link_scores(view, links), limit)


def combine(
    scored: dict[str, dict[str, float]],
    weights: dict[str, float],
    limit: int,
) -> list[str]:
    """Merge several kinds of link into one capped list of added tools.

    Each kind's scores are divided by that kind's best score, so kinds with
    large raw weights do not drown the others, then summed with ``weights``.

    Args:
        scored: For each kind, the candidate tools and their scores.
        weights: Each kind's weight; kinds missing here are left out.
        limit: How many tools to add at most.

    Returns:
        Up to ``limit`` tools, best first.
    """
    total: dict[str, float] = defaultdict(float)
    for kind, weight in weights.items():
        scores = scored.get(kind, {})
        best = max(scores.values(), default=0.0)
        if best <= 0:
            continue
        for tool_id, score in scores.items():
            total[tool_id] += weight * score / best
    return _top(dict(total), limit)


def expand_by_goal(
    view: list[str],
    remembered: list[str],
    limit: int,
) -> list[str]:
    """Return up to ``limit`` remembered tools for the goal that the view lacks."""
    shown = set(view)
    return [tool_id for tool_id in remembered if tool_id not in shown][:limit]


def score_task(
    expected: list[str],
    views: list[list[str]],
    additions: list[list[str]],
    read_only: dict[str, bool],
) -> TaskScore:
    """Score one task: every expected tool shown in any view, before and after."""
    before = {tool_id for view in views for tool_id in view}
    added = {tool_id for extra in additions for tool_id in extra} - before
    wanted = set(expected)
    return TaskScore(
        shown_before=wanted <= before,
        shown_after=wanted <= before | added,
        added=sum(len(extra) for extra in additions),
        added_expected=len(added & wanted),
        added_writes=sum(not read_only.get(tool_id, True) for tool_id in added),
        queries=len(views),
    )

"""Personal memory: rank one caller's past searches against a new query. No I/O.

A past search counts when its vector is close to the new query's and it led to
tool calls. A tool is returned once at least ``min_obs`` such searches led to
it, because one inferred match may be a coincidence (design, Personal memory).
"""

import math
from collections import defaultdict
from datetime import datetime

from .constants import (
    OUTCOME_FAILED,
    OUTCOME_SUCCEEDED,
    SCOPE_YOU,
)
from .schemas import (
    SearchRecord,
    ToolRef,
    WorkedBefore,
)


def cosine(
    first: list[float],
    second: list[float],
) -> float:
    """Cosine similarity of two vectors; 0.0 when either is empty or zero."""
    if not first or not second or len(first) != len(second):
        return 0.0
    dot = sum(a * b for a, b in zip(first, second, strict=True))
    norms = math.sqrt(sum(a * a for a in first)) * math.sqrt(sum(b * b for b in second))
    return dot / norms if norms else 0.0


def _tool_stats(
    matched: list[tuple[float, SearchRecord]],
) -> dict[tuple[str, str], dict[str, float]]:
    """Per tool: how many matched searches led to it, their best score and mean position."""
    stats: dict[tuple[str, str], dict[str, float]] = defaultdict(
        lambda: {"obs": 0.0, "score": 0.0, "position": 0.0}
    )
    for score, record in matched:
        seen: set[tuple[str, str]] = set()
        for position, ref in enumerate(record.used):
            key = (ref.route, ref.tool)
            if key in seen:
                continue
            seen.add(key)
            entry = stats[key]
            entry["obs"] += 1
            entry["score"] = max(entry["score"], score)
            entry["position"] += position
    for entry in stats.values():
        entry["position"] /= entry["obs"]
    return stats


def worked_before(
    records: list[SearchRecord],
    query_vector: list[float],
    min_score: float,
    min_obs: int,
    max_tools: int,
) -> WorkedBefore | None:
    """Build the caller's "worked before" entry for a query, or None.

    Args:
        records: The caller's learned search records.
        query_vector: The new query's vector, from the search's own model.
        min_score: Cosine similarity a past search needs to count.
        min_obs: Matching searches a tool needs before it is returned.
        max_tools: Most tools to return.

    Returns:
        One entry with the qualifying tools, most often used first and then in
        the order they were used, or None when no tool qualifies.
    """
    matched = [(cosine(record.vector, query_vector), record) for record in records]
    matched = [(score, record) for score, record in matched if score >= min_score]
    succeeded = [(s, r) for s, r in matched if r.outcome == OUTCOME_SUCCEEDED]
    stats = _tool_stats(succeeded)
    chosen = [key for key, entry in stats.items() if entry["obs"] >= min_obs]
    if not chosen:
        return None
    chosen.sort(key=lambda key: (-stats[key]["obs"], stats[key]["position"], key))
    chosen = chosen[:max_tools]
    contributing = [r for _, r in succeeded if {(t.route, t.tool) for t in r.used} & set(chosen)]
    latest: datetime = max(record.created_at for record in contributing)
    return WorkedBefore(
        scope=SCOPE_YOU,
        tools=[ToolRef(route=route, tool=tool) for route, tool in chosen],
        succeeded=len(contributing),
        failed=sum(1 for _, r in matched if r.outcome == OUTCOME_FAILED),
        last_used=latest.date().isoformat(),
    )

"""Personal memory: rank one caller's past searches against a new query. No I/O.

A past search counts when its vector is close to the new query's and it led to
tool calls. A tool is returned once at least ``min_obs`` such searches led to
it, because one inferred match may be a coincidence (design, Personal memory).

A search can also carry a use case, the agent's one-sentence summary of what
the user is trying to do. Use cases match each other by meaning and by words
(hybrid): the mean of the vectors' cosine and a TF-IDF cosine over their terms
(eval finding 49). Terms are stored hashed, never as text.
"""

import hashlib
import math
import re
from collections import Counter, defaultdict
from datetime import datetime

from .constants import (
    OUTCOME_FAILED,
    OUTCOME_SUCCEEDED,
    SCOPE_YOU,
    TERM_HASH_CHARS,
    TERM_STOPWORDS,
    USE_CASE_SHARE_OF_BEST,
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


def use_case_terms(
    text: str,
) -> list[str]:
    """The use case's words and ids, lower-cased, without stopwords, each hashed."""
    words = re.findall(r"[a-z0-9][a-z0-9\-_/.]*", text.lower())
    kept = [word.strip(".") for word in words if word.strip(".") not in TERM_STOPWORDS]
    return [hashlib.sha256(word.encode()).hexdigest()[:TERM_HASH_CHARS] for word in kept if word]


def _tfidf(
    terms: list[str],
    idf: dict[str, float],
) -> dict[str, float]:
    return {term: count * idf.get(term, 1.0) for term, count in Counter(terms).items()}


def sparse_cosine(
    first: dict[str, float],
    second: dict[str, float],
) -> float:
    """Cosine similarity of two sparse weight maps; 0.0 when either is empty."""
    dot = sum(weight * second.get(term, 0.0) for term, weight in first.items())
    norms = math.sqrt(sum(w * w for w in first.values())) * math.sqrt(
        sum(w * w for w in second.values())
    )
    return dot / norms if norms else 0.0


def use_case_scores(
    records: list[SearchRecord],
    vector: list[float],
    terms: list[str],
) -> list[float]:
    """Hybrid score of each record's use case against a new one; 0.0 for records without one.

    Args:
        records: The caller's learned search records.
        vector: The new use case's vector, from the search's own model.
        terms: The new use case's hashed terms, from ``use_case_terms``.

    Returns:
        One score per record, in order: the mean of the vectors' cosine and the
        TF-IDF cosine of the terms, with IDF over the caller's use cases.
    """
    documents = [r.use_case_terms for r in records if r.use_case_vector] + [terms]
    frequency: Counter[str] = Counter()
    for document in documents:
        frequency.update(set(document))
    count = len(documents)
    idf = {term: math.log((1 + count) / (1 + n)) + 1.0 for term, n in frequency.items()}
    new_weights = _tfidf(terms, idf)
    scores = []
    for record in records:
        if not record.use_case_vector:
            scores.append(0.0)
            continue
        lexical = sparse_cosine(_tfidf(record.use_case_terms, idf), new_weights)
        scores.append((cosine(record.use_case_vector, vector) + lexical) / 2)
    return scores


def use_case_cutoff(
    records: list[SearchRecord],
    scores: list[float],
    lowest: float,
) -> float:
    """The score a past search's use case needs to count, following the best match.

    Args:
        records: The caller's learned search records.
        scores: One score per record, from ``use_case_scores``.
        lowest: The cut-off never goes below this.

    Returns:
        ``USE_CASE_SHARE_OF_BEST`` of the best score among searches that succeeded,
        or ``lowest`` when that is higher.
    """
    succeeded = [s for s, r in zip(scores, records, strict=True) if r.outcome == OUTCOME_SUCCEEDED]
    return max(lowest, USE_CASE_SHARE_OF_BEST * max(succeeded, default=0.0))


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
    scores = [cosine(record.vector, query_vector) for record in records]
    return worked_before_scored(records, scores, min_score, min_obs, max_tools)


def worked_before_scored(
    records: list[SearchRecord],
    scores: list[float],
    min_score: float,
    min_obs: int,
    max_tools: int,
) -> WorkedBefore | None:
    """Build the "worked before" entry from each record's score against the new search.

    Args:
        records: The caller's learned search records.
        scores: One score per record, from ``cosine`` or ``use_case_scores``.
        min_score: Score a past search needs to count.
        min_obs: Matching searches a tool needs before it is returned.
        max_tools: Most tools to return.

    Returns:
        As ``worked_before``.
    """
    matched = [(s, r) for s, r in zip(scores, records, strict=True) if s >= min_score]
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


def _flow(
    record: SearchRecord,
) -> list[tuple[str, str]]:
    """The record's tools in the order first called, each once."""
    flow: list[tuple[str, str]] = []
    for ref in record.used:
        key = (ref.route, ref.tool)
        if key not in flow:
            flow.append(key)
    return flow


def worked_before_flows(
    records: list[SearchRecord],
    scores: list[float],
    min_score: float,
    min_obs: int,
    max_tools: int,
    max_flows: int,
) -> list[WorkedBefore]:
    """Return the closest past tasks as separate flows, each with its tools in call order.

    ``worked_before_scored`` pools every matching search's tools and ranks them
    by how many searches led to each, so on a long flow the steps come back out
    of order (eval finding 54). Here each entry is one past search's chain, the
    best-scoring first. A chain whose tools are all in a chosen flow adds
    nothing and is skipped.

    Args:
        records: The caller's learned search records.
        scores: One score per record, from ``cosine`` or ``use_case_scores``.
        min_score: Score a past search needs to count.
        min_obs: Matching searches whose tools all lie in a flow before it is returned.
        max_tools: Most tools per flow.
        max_flows: Most flows to return.

    Returns:
        Up to ``max_flows`` entries, closest first; empty when none qualifies.
    """
    matched = [(s, r) for s, r in zip(scores, records, strict=True) if s >= min_score]
    succeeded = sorted(
        ((s, r) for s, r in matched if r.outcome == OUTCOME_SUCCEEDED),
        key=lambda pair: (-pair[0], -pair[1].created_at.timestamp()),
    )
    failed = sum(1 for _, r in matched if r.outcome == OUTCOME_FAILED)
    entries: list[WorkedBefore] = []
    chosen: list[set[tuple[str, str]]] = []
    for _, record in succeeded:
        flow = _flow(record)
        if not flow or any(set(flow) <= tools for tools in chosen):
            continue
        support = [r for _, r in succeeded if set(_flow(r)) <= set(flow)]
        if len(support) < min_obs:
            continue
        chosen.append(set(flow))
        entries.append(
            WorkedBefore(
                scope=SCOPE_YOU,
                tools=[ToolRef(route=route, tool=tool) for route, tool in flow[:max_tools]],
                succeeded=len(support),
                failed=failed,
                last_used=max(r.created_at for r in support).date().isoformat(),
            )
        )
        if len(entries) >= max_flows:
            break
    return entries

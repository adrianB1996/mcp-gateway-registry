"""Shared use cases: pool callers' successful searches into goals, and match new ones. No I/O.

A share pass joins each successful search that had a use case to its nearest
shared use case when their use cases read alike (the hybrid score personal
memory uses) and the tools overlap; otherwise the search starts a new use case
(design, Shared use cases, steps 1 to 4). Tool overlap keeps goals that read
alike but use other tools apart, such as a contractor's and an employee's
onboarding.

Other callers see a use case, and a tool in it, only once at least
``min_users`` distinct callers joined or used it, so one account cannot place a
tool in everyone's results (design rule 6 and the poisoning test). A tool also
needs to be used by at least a third of the use case's searches and to be no
more common across all use cases than inside this one (lift of at least 1, the
pointwise mutual information check of design step 5).

Callers are kept only as truncated SHA-256 hashes. What reaches an agent is a
use case id, tools that already exist, and counts.
"""

import hashlib
import math
import secrets
from collections import Counter, defaultdict
from datetime import datetime

from .constants import (
    CALLER_HASH_CHARS,
    OUTCOME_SUCCEEDED,
    SCOPE_SHARED,
    USE_CASE_ID_BYTES,
    USE_CASE_ID_PREFIX,
)
from .memory import (
    cosine,
    sparse_cosine,
)
from .schemas import (
    SearchRecord,
    SharedTool,
    SharedUseCase,
    ToolRef,
    WorkedBefore,
)

# Share of a use case's searches a tool needs before it is offered.
MIN_TOOL_SHARE: float = 1 / 3
# Share of a use case's searches a tool needs to count in the join's overlap check.
CORE_TOOL_SHARE: float = 0.5

ToolKey = tuple[str, str]


def caller_key(
    caller: str,
) -> str:
    """The caller as shared use cases keep it: a truncated SHA-256 of the username."""
    return hashlib.sha256(caller.encode()).hexdigest()[:CALLER_HASH_CHARS]


def new_use_case_id() -> str:
    """A random shared use case id."""
    return USE_CASE_ID_PREFIX + secrets.token_hex(USE_CASE_ID_BYTES)


def _record_tools(
    record: SearchRecord,
) -> list[ToolKey]:
    """The record's tools in first-call order, each once."""
    tools: list[ToolKey] = []
    for ref in record.used:
        key = (ref.route, ref.tool)
        if key not in tools:
            tools.append(key)
    return tools


def _core_tools(
    use_case: SharedUseCase,
) -> set[ToolKey]:
    """Tools at least half of the use case's searches used."""
    need = max(1.0, use_case.records * CORE_TOOL_SHARE)
    return {(t.route, t.tool) for t in use_case.tools if t.records >= need}


def _jaccard(
    first: set[ToolKey],
    second: set[ToolKey],
) -> float:
    union = first | second
    return len(first & second) / len(union) if union else 0.0


def hybrid_scores(
    use_cases: list[SharedUseCase],
    vector: list[float],
    terms: list[str],
) -> list[float]:
    """Hybrid score of each use case against a new use case.

    Args:
        use_cases: Shared use cases.
        vector: The new use case's vector.
        terms: The new use case's hashed terms.

    Returns:
        One score per use case, in order: the mean of the vector cosine and the
        TF-IDF cosine of the terms, with IDF over the use cases and the new one.
    """
    frequency: Counter[str] = Counter(set(terms))
    for use_case in use_cases:
        frequency.update(use_case.terms.keys())
    count = len(use_cases) + 1
    idf = {term: math.log((1 + count) / (1 + n)) + 1.0 for term, n in frequency.items()}
    new_weights = {term: n * idf[term] for term, n in Counter(terms).items()}
    scores = []
    for use_case in use_cases:
        weights = {term: n * idf[term] for term, n in use_case.terms.items()}
        lexical = sparse_cosine(weights, new_weights)
        scores.append((cosine(use_case.vector, vector) + lexical) / 2)
    return scores


def _start(
    record: SearchRecord,
    key: str,
    tools: list[ToolKey],
    now: datetime,
) -> SharedUseCase:
    return SharedUseCase(
        use_case_id=new_use_case_id(),
        vector=list(record.use_case_vector or []),
        terms=dict(Counter(record.use_case_terms)),
        users=[key],
        records=1,
        tools=[
            SharedTool(route=route, tool=tool, users=[key], records=1, position_sum=float(position))
            for position, (route, tool) in enumerate(tools)
        ],
        created_at=now,
        updated_at=now,
    )


def _join(
    use_case: SharedUseCase,
    record: SearchRecord,
    key: str,
    tools: list[ToolKey],
    now: datetime,
) -> None:
    """Add one search to a use case: move its vector, add its words, users and tool counts."""
    n = use_case.records
    new_vector = record.use_case_vector or []
    use_case.vector = [
        (old * n + new) / (n + 1) for old, new in zip(use_case.vector, new_vector, strict=True)
    ]
    terms = Counter(use_case.terms)
    terms.update(record.use_case_terms)
    use_case.terms = dict(terms)
    if key not in use_case.users:
        use_case.users.append(key)
    use_case.records = n + 1
    by_key = {(t.route, t.tool): t for t in use_case.tools}
    for position, (route, tool) in enumerate(tools):
        shared = by_key.get((route, tool))
        if shared is None:
            shared = SharedTool(route=route, tool=tool)
            use_case.tools.append(shared)
            by_key[(route, tool)] = shared
        if key not in shared.users:
            shared.users.append(key)
        shared.records += 1
        shared.position_sum += position
    use_case.updated_at = now


def _subtract(
    use_case: SharedUseCase,
    record: SearchRecord,
) -> None:
    """Take one joined search back out of a use case: the reverse of _join, but for users."""
    n = use_case.records
    vector = record.use_case_vector or []
    if n > 1 and len(vector) == len(use_case.vector):
        use_case.vector = [
            (old * n - new) / (n - 1) for old, new in zip(use_case.vector, vector, strict=True)
        ]
    terms = Counter(use_case.terms)
    terms.subtract(record.use_case_terms)
    use_case.terms = {term: count for term, count in terms.items() if count > 0}
    use_case.records = max(0, n - 1)
    by_key = {(t.route, t.tool): t for t in use_case.tools}
    for position, tool_key in enumerate(_record_tools(record)):
        shared = by_key.get(tool_key)
        if shared is not None:
            shared.records = max(0, shared.records - 1)
            shared.position_sum = max(0.0, shared.position_sum - position)


def _drop_user(
    use_case: SharedUseCase,
    key: str,
) -> None:
    """Remove a hashed caller from a use case and its tools; drop tools nobody is left on."""
    use_case.users = [user for user in use_case.users if user != key]
    kept = []
    for tool in use_case.tools:
        tool.users = [user for user in tool.users if user != key]
        if tool.users and tool.records > 0:
            kept.append(tool)
    use_case.tools = kept


def _nearest(
    use_cases: list[SharedUseCase],
    record: SearchRecord,
    tools: list[ToolKey],
    join_score: float,
    min_overlap: float,
) -> SharedUseCase | None:
    """The closest use case the record reads like and shares enough tools with, or None."""
    if not use_cases:
        return None
    scores = hybrid_scores(use_cases, record.use_case_vector or [], record.use_case_terms)
    ranked = sorted(zip(scores, use_cases, strict=True), key=lambda pair: -pair[0])
    for score, use_case in ranked:
        if score < join_score:
            return None
        if _jaccard(set(tools), _core_tools(use_case)) >= min_overlap:
            return use_case
    return None


def join_records(
    records: list[SearchRecord],
    use_cases: list[SharedUseCase],
    now: datetime,
    join_score: float,
    min_overlap: float,
) -> tuple[list[SharedUseCase], list[SearchRecord], int]:
    """Join successful searches with a use case into shared use cases.

    Args:
        records: Learned search records not shared yet, oldest first.
        use_cases: The current shared use cases; changed in place.
        now: Time of the pass.
        join_score: Hybrid score a search needs to join a use case.
        min_overlap: Jaccard overlap of its tools with the use case's core tools.

    Returns:
        The use cases, the records that were joined or started one (each with
        its use_case_id set), and how many use cases were created.
    """
    joined: list[SearchRecord] = []
    created = 0
    for record in records:
        tools = _record_tools(record)
        if record.outcome != OUTCOME_SUCCEEDED or not tools or not record.use_case_vector:
            continue
        key = caller_key(record.caller)
        target = _nearest(use_cases, record, tools, join_score, min_overlap)
        if target is None:
            target = _start(record, key, tools, now)
            use_cases.append(target)
            created += 1
        else:
            _join(target, record, key, tools, now)
        record.use_case_id = target.use_case_id
        joined.append(record)
    return use_cases, joined, created


def _global_tool_records(
    use_cases: list[SharedUseCase],
) -> tuple[dict[ToolKey, int], int]:
    counts: dict[ToolKey, int] = defaultdict(int)
    for use_case in use_cases:
        for tool in use_case.tools:
            counts[(tool.route, tool.tool)] += tool.records
    return counts, sum(use_case.records for use_case in use_cases)


def _offered_tools(
    use_case: SharedUseCase,
    min_users: int,
    global_counts: dict[ToolKey, int],
    total_records: int,
) -> list[SharedTool]:
    """The use case's tools enough callers used, that it uses often and not just everywhere."""
    kept = []
    for tool in use_case.tools:
        share = tool.records / use_case.records
        overall = global_counts[(tool.route, tool.tool)] / total_records
        if len(tool.users) >= min_users and share >= MIN_TOOL_SHARE and share >= overall:
            kept.append(tool)
    kept.sort(key=lambda t: (-len(t.users), t.position_sum / t.records))
    return kept


def visible(
    use_case: SharedUseCase,
    min_users: int,
) -> bool:
    """True when enough distinct callers joined the use case for others to see it."""
    return len(use_case.users) >= min_users


def shared_entries(
    use_cases: list[SharedUseCase],
    scores: list[float],
    caller: str,
    min_score: float,
    min_users: int,
    max_tools: int,
    max_entries: int,
) -> list[WorkedBefore]:
    """Shared "worked before" entries for a search, closest use case first.

    A use case the caller joined is left out: their own history already covers
    it. An entry whose tools a closer entry already holds is skipped.

    Args:
        use_cases: Shared use cases.
        scores: Each use case's hybrid score against the search's use case.
        caller: The searching caller's username.
        min_score: Score a use case needs to match.
        min_users: Distinct callers a use case and each offered tool need.
        max_tools: Most tools per entry.
        max_entries: Most entries.

    Returns:
        Up to ``max_entries`` entries with scope "shared".
    """
    key = caller_key(caller)
    global_counts, total_records = _global_tool_records(use_cases)
    ranked = sorted(zip(scores, use_cases, strict=True), key=lambda pair: -pair[0])
    entries: list[WorkedBefore] = []
    chosen: list[set[ToolKey]] = []
    for score, use_case in ranked:
        if score < min_score or len(entries) >= max_entries:
            break
        if not visible(use_case, min_users) or key in use_case.users:
            continue
        tools = _offered_tools(use_case, min_users, global_counts, total_records)[:max_tools]
        keys = {(t.route, t.tool) for t in tools}
        if not tools or any(keys <= earlier for earlier in chosen):
            continue
        chosen.append(keys)
        entries.append(
            WorkedBefore(
                scope=SCOPE_SHARED,
                use_case_id=use_case.use_case_id,
                users=len(use_case.users),
                tools=[ToolRef(route=t.route, tool=t.tool) for t in tools],
                succeeded=use_case.records,
                failed=0,
                last_used=use_case.updated_at.date().isoformat(),
            )
        )
    return entries


def remove_caller(
    use_cases: list[SharedUseCase],
    records: list[SearchRecord],
    caller: str,
    now: datetime,
) -> tuple[list[SharedUseCase], list[str]]:
    """Remove a caller from the shared use cases they joined, for a history deletion.

    Each of the caller's shared searches that names its use case is taken back
    out of it (count, words, vector and tool counts). The caller's hashed name
    is then removed from every use case given, which also covers searches
    shared before searches kept their use case id.

    Args:
        use_cases: The use cases that list the caller; changed in place.
        records: The caller's searches that a share pass joined.
        caller: The caller's username.
        now: Time of the deletion.

    Returns:
        The use cases to save, and the ids of those left with no user, search
        or tool, to delete.
    """
    key = caller_key(caller)
    by_id = {use_case.use_case_id: use_case for use_case in use_cases}
    for record in records:
        target = by_id.get(record.use_case_id or "")
        if target is not None:
            _subtract(target, record)
    changed: list[SharedUseCase] = []
    emptied: list[str] = []
    for use_case in use_cases:
        _drop_user(use_case, key)
        if not use_case.users or use_case.records == 0 or not use_case.tools:
            emptied.append(use_case.use_case_id)
        else:
            use_case.updated_at = now
            changed.append(use_case)
    return changed, emptied

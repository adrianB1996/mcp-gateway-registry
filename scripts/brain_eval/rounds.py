"""Learning-curve rounds: which tasks run in each round, held-out goals and callers.

The learning-curve test (docs/design/knowledge-graph-search.md, Eval, and
finding 43) runs the same goals several times with learning in between:

- round 1: every repeated goal in its first phrasing;
- round 2: the same goals in their second phrasing;
- round 3: their third phrasing, plus the held-out goals, seen for the first time.

A goal with group variants (``tools_by_group``) is one unit per group, because
each variant expects different tools. Held-out goals are about a quarter of all
goals, chosen by a fixed rule from the corpus alone, so every arm and run holds
out the same goals.

Several eval callers take turns so that one caller's calls are not joined to
its next search, without the idle pause Phase 2 used. Each unit belongs to one
caller, as a real user's goals would. The group variants go to different
callers, since one person works in one group.

Everything here is pure: no I/O.
"""

import hashlib
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from brain_eval.corpus import Corpus, Task

ROUNDS: int = 3
# Every HELD_OUT_EVERY-th goal, in stratified order, is held out: a quarter.
HELD_OUT_EVERY: int = 4
# Group variants go to these callers (modulo the number of callers).
GROUP_CALLERS: dict[str, int] = {"amer": 0, "emea": 1}


def goal_unit(
    task: Task,
) -> str:
    """The unit a task repeats: its goal, plus its group for a group goal."""
    return f"{task.goal_id}-{task.group}" if task.group else task.goal_id


def phrasing_number(
    task: Task,
) -> int:
    """The task's phrasing, from 1, read from its id (``<goal>-<n>`` or ``<goal>-<n>-<group>``).

    Raises:
        ValueError: The id does not follow the corpus's naming.
    """
    stem = task.id.removeprefix(f"{task.goal_id}-")
    number = stem.split("-", 1)[0]
    if stem == task.id or not number.isdigit():
        raise ValueError(f"Task id {task.id} does not name a phrasing of goal {task.goal_id}")
    return int(number)


def _stable_hash(
    text: str,
) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def held_out_goals(
    corpus: Corpus,
    every: int = HELD_OUT_EVERY,
) -> set[str]:
    """Pick the held-out goals: every Nth goal ordered by tool count, domain and a hash.

    Ordering by tool count first and domain second spreads the held-out goals
    evenly over both; the hash breaks ties without favouring any name.

    Returns:
        Goal ids, about one in ``every``.
    """
    first: dict[str, Task] = {}
    for task in corpus.tasks:
        first.setdefault(task.goal_id, task)
    ordered = sorted(
        first.values(),
        key=lambda t: (len(t.expected_tools), t.domain, _stable_hash(t.goal_id)),
    )
    return {task.goal_id for task in ordered[::every]}


def round_tasks(
    corpus: Corpus,
    round_number: int,
    held_out: set[str],
    every: int = 1,
) -> list[Task]:
    """Return one round's tasks, in corpus order.

    Args:
        corpus: The corpus.
        round_number: 1 to ``ROUNDS``.
        held_out: Goal ids held out until the last round.
        every: Keep every Nth unit, for a short check; 1 keeps all.

    Returns:
        The round's tasks: each repeated unit's phrasing ``round_number``, and in
        the last round also each held-out unit's phrasing ``ROUNDS``.

    Raises:
        ValueError: The round is out of range, every is below 1, or a unit has
            fewer phrasings than rounds.
    """
    if not 1 <= round_number <= ROUNDS:
        raise ValueError(f"round must be 1 to {ROUNDS}, got {round_number}")
    if every < 1:
        raise ValueError(f"every must be at least 1, got {every}")
    by_unit: dict[str, dict[int, Task]] = defaultdict(dict)
    for task in corpus.tasks:
        by_unit[goal_unit(task)][phrasing_number(task)] = task
    kept = list(by_unit)[::every]
    chosen = []
    for unit in kept:
        phrasings = by_unit[unit]
        if len(phrasings) < ROUNDS:
            raise ValueError(f"{unit} has {len(phrasings)} phrasings; rounds need {ROUNDS}")
        goal = phrasings[1].goal_id
        if goal not in held_out:
            chosen.append(phrasings[round_number])
        elif round_number == ROUNDS:
            chosen.append(phrasings[ROUNDS])
    order = {task.id: index for index, task in enumerate(corpus.tasks)}
    return sorted(chosen, key=lambda task: order[task.id])


def assign_callers(
    tasks: Sequence[Task],
    callers: int,
) -> dict[str, int]:
    """Give each unit a caller: group variants by group, every other unit to the least busy.

    Group variants are placed first; the rest follow in the order they first
    appear, each to the caller with the fewest units so far (the lowest index on
    a tie), so the callers end up with about the same number of units.

    Args:
        tasks: Tasks of any rounds.
        callers: How many callers take turns.

    Returns:
        Unit to caller index, from 0.

    Raises:
        ValueError: callers is below 1.
    """
    if callers < 1:
        raise ValueError(f"callers must be at least 1, got {callers}")
    assigned: dict[str, int] = {}
    load = [0] * callers
    for task in tasks:
        unit = goal_unit(task)
        if task.group in GROUP_CALLERS and unit not in assigned:
            assigned[unit] = GROUP_CALLERS[task.group] % callers
            load[assigned[unit]] += 1
    for task in tasks:
        unit = goal_unit(task)
        if unit not in assigned:
            assigned[unit] = load.index(min(load))
            load[assigned[unit]] += 1
    return assigned


def interleave(
    tasks: Sequence[Task],
    caller_of: dict[str, int],
) -> list[Task]:
    """Order tasks so callers take turns, keeping each caller's tasks in their order.

    When one caller runs out, the others continue in turn.
    """
    queues: dict[int, list[Task]] = defaultdict(list)
    for task in tasks:
        queues[caller_of[goal_unit(task)]].append(task)
    ordered: list[Task] = []
    while any(queues.values()):
        for caller in sorted(queues):
            if queues[caller]:
                ordered.append(queues[caller].pop(0))
    return ordered


def _rate(
    values: list[float],
) -> float | None:
    return round(sum(values) / len(values), 4) if values else None


def _median(
    values: list[float],
) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    if len(ordered) % 2:
        return round(ordered[middle], 4)
    return round((ordered[middle - 1] + ordered[middle]) / 2, 4)


def _slice_measures(
    tasks: list[dict[str, Any]],
) -> dict[str, Any]:
    """Mean measures over task records from a report (dicts, as filed)."""
    searches = [s for task in tasks for s in task.get("search_details", [])]
    added = [s for s in searches if s.get("added")]
    completed = [task for task in tasks if task["completed"] >= 1.0]
    return {
        "tasks": len(tasks),
        "completion": _rate([task["completed"] for task in tasks]),
        "clean_completion": _rate(
            [task["clean_completed"] for task in tasks if "clean_completed" in task]
        ),
        "steps": _rate([float(task["steps"]) for task in tasks]),
        "steps_per_completed": _rate([float(task["steps"]) for task in completed]),
        "searches": _rate([float(len(task["searches"])) for task in tasks]),
        "calls": _rate([float(len(task["called"])) for task in tasks]),
        "extra_calls": _rate([float(task["extra_calls"]) for task in tasks]),
        "unknown_calls": _rate([float(task["unknown_calls"]) for task in tasks]),
        "unrequested_writes": _rate(
            [
                float(len(task["unrequested_writes"]))
                for task in tasks
                if "unrequested_writes" in task
            ]
        ),
        "median_seconds": _median([task["elapsed_seconds"] for task in tasks]),
        "max_prompt_tokens": _rate(
            [float(task["max_prompt_tokens"]) for task in tasks if task.get("max_prompt_tokens")]
        ),
        "searches_with_additions": _rate([1.0 if s.get("added") else 0.0 for s in searches]),
        "additions_used": _rate([1.0 if s.get("added_used") else 0.0 for s in added]),
        "median_search_seconds": _median(
            [s["latency_seconds"] for s in searches if s.get("latency_seconds") is not None]
        ),
    }


def round_measures(
    tasks: Sequence[dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Summarise a learning-curve report's tasks per round, repeated and held-out apart.

    Args:
        tasks: Task records with ``round`` and ``held_out``; others are skipped.

    Returns:
        ``"round N, repeated"`` or ``"round N, held-out"`` to its measures, in round order.
    """
    groups: dict[tuple[int, bool], list[dict[str, Any]]] = defaultdict(list)
    for task in tasks:
        if task.get("round") is not None:
            groups[(task["round"], bool(task.get("held_out")))].append(task)
    return {
        f"round {number}, {'held-out' if held else 'repeated'}": _slice_measures(group)
        for (number, held), group in sorted(groups.items())
    }

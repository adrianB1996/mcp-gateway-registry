"""Rules for giving each tool call to a search, and how well each rule does.

The gateway sees a caller's searches and tool calls in time order, and nothing
links a call to the search that led to it. Phase 2's memory needs that link:
a search's goal is remembered with the tools used for it. This module holds the
candidate rules and scores them against task runs where the true owner of
every call is known:

- ``next_search``: a call belongs to the caller's most recent search, until
  their next search (the design's rule, without its "different goal" test).
- ``chain``: a search also keeps the calls of the searches that follow it while
  the caller stays active, that is, while no gap between events exceeds
  ``gap_seconds``, up to ``max_searches`` searches.
- ``window``: a search keeps every call made within ``window_seconds`` of it.

Everything here takes and returns plain data.
"""

from collections import Counter
from collections.abc import Iterable
from datetime import datetime

from pydantic import BaseModel

SEARCH_TOOLS: frozenset[str] = frozenset({"search_registry", "intelligent_tool_finder"})


class Event(BaseModel):
    """One audited call by the caller, in time order."""

    time: datetime
    kind: str
    tool: str
    task: str | None = None


class RuleScore(BaseModel):
    """How a rule did on the first search of each task, and on every search."""

    tasks: int
    recall: float
    leakage: float
    complete_tasks: int
    call_leakage: float


def _search_indexes(
    events: list[Event],
) -> list[int]:
    return [index for index, event in enumerate(events) if event.kind == "search"]


def attribute_next_search(
    events: list[Event],
) -> dict[int, list[int]]:
    """Give each call to the most recent search, until the next search.

    Returns:
        For each search's index in ``events``, the indexes of its calls.
    """
    owned: dict[int, list[int]] = {}
    current: int | None = None
    for index, event in enumerate(events):
        if event.kind == "search":
            current = index
            owned[index] = []
        elif event.kind == "call" and current is not None:
            owned[current].append(index)
    return owned


def attribute_chain(
    events: list[Event],
    gap_seconds: float,
    max_searches: int,
    idle_seconds: float | None = None,
) -> dict[int, list[int]]:
    """Give each search its own calls and those of the searches that follow it.

    A later search continues the chain when the caller was idle for no more
    than ``gap_seconds`` before it: an agent searching for the next step of a
    task searches again within seconds, while a new task usually follows a
    pause. The chain also ends once it has reached ``max_searches`` searches,
    and at any idle gap longer than ``idle_seconds``, which stops a new task
    that starts with calls instead of a search from joining the last one.
    """
    owned: dict[int, list[int]] = {}
    for start in _search_indexes(events):
        calls: list[int] = []
        searches = 1
        for index in range(start + 1, len(events)):
            gap = (events[index].time - events[index - 1].time).total_seconds()
            if idle_seconds is not None and gap > idle_seconds:
                break
            if events[index].kind == "search":
                searches += 1
                if gap > gap_seconds or searches > max_searches:
                    break
            elif events[index].kind == "call":
                calls.append(index)
        owned[start] = calls
    return owned


def attribute_window(
    events: list[Event],
    window_seconds: float,
) -> dict[int, list[int]]:
    """Give each search every call made within ``window_seconds`` after it."""
    owned: dict[int, list[int]] = {}
    for start in _search_indexes(events):
        limit = events[start].time.timestamp() + window_seconds
        owned[start] = [
            index
            for index in range(start + 1, len(events))
            if events[index].kind == "call" and events[index].time.timestamp() <= limit
        ]
    return owned


def _first_searches(
    events: list[Event],
) -> dict[str, int]:
    first: dict[str, int] = {}
    for index, event in enumerate(events):
        if event.kind == "search" and event.task is not None:
            first.setdefault(event.task, index)
    return first


def score_rule(
    events: list[Event],
    owned: dict[int, list[int]],
    tasks: Iterable[str] | None = None,
) -> RuleScore:
    """Score an attribution against the true owner of each call.

    Recall and leakage are measured on each task's first search, the one that
    states the goal: recall is the share of the task's distinct tools that the
    search was given, leakage the share of the tools it was given that belong
    to other tasks. ``call_leakage`` counts, over every search, the share of
    attributed calls that belong to another task.

    Args:
        events: The timeline, each event labelled with its task.
        owned: The attribution, from one of the ``attribute_*`` functions.
        tasks: Score only these tasks; all tasks when None.
    """
    wanted = set(tasks) if tasks is not None else None
    task_tools: dict[str, set[str]] = {}
    for event in events:
        if event.kind == "call" and event.task is not None:
            task_tools.setdefault(event.task, set()).add(event.tool)
    recalls, leaks, complete = [], [], 0
    for task, start in _first_searches(events).items():
        if (wanted is not None and task not in wanted) or task not in task_tools:
            continue
        given = {events[index].tool for index in owned.get(start, [])}
        foreign = {events[i].tool for i in owned.get(start, []) if events[i].task != task}
        recalls.append(len(given & task_tools[task]) / len(task_tools[task]))
        leaks.append(len(foreign - task_tools[task]) / len(given) if given else 0.0)
        complete += task_tools[task] <= given
    counts: Counter = Counter()
    for start, calls in owned.items():
        if wanted is not None and events[start].task not in wanted:
            continue
        for index in calls:
            counts["foreign" if events[index].task != events[start].task else "own"] += 1
    total = counts["own"] + counts["foreign"]
    return RuleScore(
        tasks=len(recalls),
        recall=sum(recalls) / len(recalls) if recalls else 0.0,
        leakage=sum(leaks) / len(leaks) if leaks else 0.0,
        complete_tasks=complete,
        call_leakage=counts["foreign"] / total if total else 0.0,
    )


def label_events(
    events: list[Event],
    tasks: list[dict],
) -> tuple[list[Event], int]:
    """Label a timeline of sequential task runs with the task each event came from.

    Tasks ran one after another, in report order. Each task owns as many
    searches and skill loads as its report lists, and the calls its report
    lists as invocations. A task ends once those are used up and the next event
    is a search, a skill load or a call it did not make.

    Args:
        events: The caller's audited events in time order, unlabelled.
        tasks: Task reports in run order, with ``task_id``, ``searches``,
            ``skills_read`` and ``invocations``.

    Returns:
        The events with ``task`` set where known, and how many reported
        invocations never appeared in the timeline.
    """
    labelled: list[Event] = []
    pointer = 0
    missing = 0
    for task in tasks:
        quota = {"search": len(task["searches"]), "skill": len(task.get("skills_read") or [])}
        remaining = Counter(task["invocations"])
        while pointer < len(events):
            event = events[pointer]
            if event.kind in quota and quota[event.kind] > 0:
                quota[event.kind] -= 1
            elif event.kind == "call" and remaining[event.tool] > 0:
                remaining[event.tool] -= 1
            elif any(quota.values()):
                pass
            else:
                break
            labelled.append(event.model_copy(update={"task": task["task_id"]}))
            pointer += 1
        missing += sum(remaining.values())
    labelled.extend(events[pointer:])
    return labelled, missing

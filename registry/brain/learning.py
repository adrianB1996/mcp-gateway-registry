"""Match a caller's tool calls to their searches. No I/O.

Nothing in a tool call names the search that led to it, so the brain matches
by caller and time with a chain rule (finding 39 in the eval's findings log):

- A search keeps the tool calls that follow it.
- It also keeps the calls of later searches while each later search comes
  within ``chain_gap_seconds`` of the caller's previous event, up to
  ``chain_max_searches`` searches. An agent that searches once per step of a
  task then has the whole task under the search that stated the goal.
- The chain ends at any idle gap longer than ``idle_seconds``, or once
  ``window_seconds`` have passed since the search.

A search is learned only once its chain has closed. Its outcome is
``succeeded`` when it led to calls and ``unused`` otherwise. Reports, which
could mark a search failed, are not part of this phase.
"""

from dataclasses import dataclass
from datetime import datetime

from .constants import (
    OUTCOME_SUCCEEDED,
    OUTCOME_UNUSED,
)
from .schemas import (
    SearchRecord,
    ToolRef,
)


@dataclass(frozen=True)
class ChainRule:
    """The thresholds of the chain rule, from the BRAIN_* settings."""

    chain_gap_seconds: float
    chain_max_searches: int
    idle_seconds: float
    window_seconds: float


@dataclass(frozen=True)
class Call:
    """One authorised tool call by the caller, from the audit records."""

    time: datetime
    tool: ToolRef


@dataclass(frozen=True)
class _Event:
    """A search or a call on the caller's timeline."""

    time: datetime
    record: SearchRecord | None = None
    call: Call | None = None


def _timeline(
    records: list[SearchRecord],
    calls: list[Call],
) -> list[_Event]:
    """Merge searches and calls in time order; a search sorts before a call at the same time."""
    events = [_Event(time=record.created_at, record=record) for record in records]
    events += [_Event(time=call.time, call=call) for call in calls]
    events.sort(key=lambda event: (event.time, event.record is None))
    return events


def _follow_chain(
    events: list[_Event],
    start: int,
    rule: ChainRule,
    now: datetime,
) -> tuple[list[ToolRef], bool]:
    """Collect the calls a search at ``events[start]`` keeps, and whether its chain closed."""
    begun = events[start].time
    previous = begun
    searches = 1
    used: list[ToolRef] = []
    for event in events[start + 1 :]:
        gap = (event.time - previous).total_seconds()
        if gap > rule.idle_seconds or (event.time - begun).total_seconds() > rule.window_seconds:
            return used, True
        if event.record is not None:
            searches += 1
            if gap > rule.chain_gap_seconds or searches > rule.chain_max_searches:
                return used, True
        elif event.call is not None:
            used.append(event.call.tool)
        previous = event.time
    idle = (now - previous).total_seconds()
    return used, idle > rule.idle_seconds or (now - begun).total_seconds() > rule.window_seconds


def learn(
    records: list[SearchRecord],
    calls: list[Call],
    rule: ChainRule,
    now: datetime,
) -> list[SearchRecord]:
    """Learn every unlearned search of one caller whose chain has closed.

    Args:
        records: The caller's searches over the period, learned or not; learned
            ones only shape the chains of the others.
        calls: The caller's authorised tool calls over the same period, gateway
            tools such as search_registry excluded.
        rule: The chain rule's thresholds.
        now: The current time; a chain still within its idle gap stays open.

    Returns:
        The newly learned records, with ``used``, ``outcome`` and ``learned_at`` set.
    """
    events = _timeline(records, calls)
    learned: list[SearchRecord] = []
    for index, event in enumerate(events):
        if event.record is None or event.record.outcome is not None:
            continue
        used, closed = _follow_chain(events, index, rule, now)
        if not closed:
            continue
        outcome = OUTCOME_SUCCEEDED if used else OUTCOME_UNUSED
        learned.append(
            event.record.model_copy(update={"used": used, "outcome": outcome, "learned_at": now})
        )
    return learned

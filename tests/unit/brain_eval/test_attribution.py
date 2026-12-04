"""Unit tests for scripts/brain_eval/attribution.py."""

from datetime import datetime, timedelta

import pytest
from brain_eval.attribution import (
    Event,
    attribute_chain,
    attribute_next_search,
    attribute_window,
    label_events,
    score_rule,
)

pytestmark = pytest.mark.unit

START = datetime(2026, 12, 4, 9, 0, 0)


def _timeline(*rows: tuple[float, str, str, str | None]) -> list[Event]:
    return [
        Event(time=START + timedelta(seconds=second), kind=kind, tool=tool, task=task)
        for second, kind, tool, task in rows
    ]


@pytest.fixture
def two_tasks() -> list[Event]:
    """Task one searches twice for two steps; task two starts after a pause."""
    return _timeline(
        (0, "search", "search_registry", "one"),
        (3, "call", "ledger/reconcile", "one"),
        (6, "search", "search_registry", "one"),
        (9, "call", "ledger/lock_period", "one"),
        (40, "search", "search_registry", "two"),
        (43, "call", "shop/get_order", "two"),
    )


class TestRules:
    def test_next_search_keeps_only_the_calls_before_the_next_search(self, two_tasks):
        owned = attribute_next_search(two_tasks)

        assert owned == {0: [1], 2: [3], 4: [5]}

    def test_chain_follows_quick_searches_and_stops_at_a_pause(self, two_tasks):
        owned = attribute_chain(two_tasks, gap_seconds=15, max_searches=5)

        assert owned[0] == [1, 3]

    def test_chain_stops_at_its_search_limit(self, two_tasks):
        owned = attribute_chain(two_tasks, gap_seconds=60, max_searches=2)

        assert owned[0] == [1, 3]
        assert owned[2] == [3, 5]

    def test_chain_stops_at_an_idle_gap_even_without_a_search(self):
        events = _timeline(
            (0, "search", "search_registry", "one"),
            (3, "call", "ledger/reconcile", "one"),
            (50, "call", "shop/get_order", "two"),
        )

        owned = attribute_chain(events, gap_seconds=15, max_searches=5, idle_seconds=30)

        assert owned[0] == [1]

    def test_window_keeps_every_call_in_time(self, two_tasks):
        owned = attribute_window(two_tasks, window_seconds=45)

        assert owned[0] == [1, 3, 5]


class TestScoreRule:
    def test_scores_recall_and_leakage_on_each_task_s_first_search(self, two_tasks):
        next_search = score_rule(two_tasks, attribute_next_search(two_tasks))
        window = score_rule(two_tasks, attribute_window(two_tasks, window_seconds=45))

        assert (next_search.recall, next_search.complete_tasks) == (0.75, 1)
        assert next_search.leakage == 0.0
        assert window.recall == 1.0
        assert window.leakage == pytest.approx(1 / 6)

    def test_scores_only_the_tasks_asked_for(self, two_tasks):
        score = score_rule(two_tasks, attribute_next_search(two_tasks), tasks=["two"])

        assert score.tasks == 1


class TestLabelEvents:
    def test_gives_each_event_to_the_task_that_reported_it(self, two_tasks):
        unlabelled = [event.model_copy(update={"task": None}) for event in two_tasks]
        tasks = [
            {
                "task_id": "one",
                "searches": ["a", "b"],
                "invocations": ["ledger/reconcile", "ledger/lock_period"],
            },
            {"task_id": "two", "searches": ["c"], "invocations": ["shop/get_order"]},
        ]

        labelled, missing = label_events(unlabelled, tasks)

        assert [event.task for event in labelled] == [event.task for event in two_tasks]
        assert missing == 0

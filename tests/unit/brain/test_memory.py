"""Unit tests for registry/brain/memory.py."""

from datetime import UTC, datetime

import pytest

from registry.brain.memory import cosine, worked_before
from registry.brain.schemas import SearchRecord, ToolRef

pytestmark = pytest.mark.unit

GOAL = [1.0, 0.0, 0.0]
NEAR = [0.95, 0.05, 0.0]
OTHER = [0.0, 1.0, 0.0]


def _record(vector, tools, outcome="succeeded", day=1):
    return SearchRecord(
        search_id=f"srch_{day}_{len(tools)}",
        caller="alice",
        created_at=datetime(2026, 12, day, tzinfo=UTC),
        vector=vector,
        used=[ToolRef(route=f"/{tool.split('/')[0]}", tool=tool.split("/")[1]) for tool in tools],
        outcome=outcome,
    )


class TestCosine:
    def test_identical_vectors_score_one(self):
        assert cosine(GOAL, GOAL) == pytest.approx(1.0)

    def test_empty_or_mismatched_vectors_score_zero(self):
        assert cosine([], GOAL) == 0.0
        assert cosine([1.0], GOAL) == 0.0


class TestWorkedBefore:
    def test_returns_tools_two_similar_searches_led_to(self):
        records = [
            _record(GOAL, ["ledger/trial_balance", "ledger/lock_period"], day=1),
            _record(NEAR, ["ledger/trial_balance", "ledger/lock_period"], day=2),
        ]

        entry = worked_before(records, GOAL, min_score=0.9, min_obs=2, max_tools=8)

        assert [(t.route, t.tool) for t in entry.tools] == [
            ("/ledger", "trial_balance"),
            ("/ledger", "lock_period"),
        ]
        assert (entry.succeeded, entry.last_used, entry.scope) == (2, "2026-12-02", "you")

    def test_needs_min_obs_searches_before_a_tool_appears(self):
        records = [_record(GOAL, ["ledger/trial_balance"])]

        assert worked_before(records, GOAL, min_score=0.9, min_obs=2, max_tools=8) is None
        assert worked_before(records, GOAL, min_score=0.9, min_obs=1, max_tools=8) is not None

    def test_ignores_dissimilar_and_unused_searches(self):
        records = [
            _record(OTHER, ["shop/get_order"], day=1),
            _record(OTHER, ["shop/get_order"], day=2),
            _record(GOAL, [], outcome="unused", day=3),
        ]

        assert worked_before(records, GOAL, min_score=0.9, min_obs=1, max_tools=8) is None

    def test_caps_the_number_of_tools(self):
        records = [_record(GOAL, ["a/one", "a/two", "a/three"])]

        entry = worked_before(records, GOAL, min_score=0.9, min_obs=1, max_tools=2)

        assert len(entry.tools) == 2

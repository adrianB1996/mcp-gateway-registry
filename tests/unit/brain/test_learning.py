"""Unit tests for registry/brain/learning.py."""

from datetime import UTC, datetime, timedelta

import pytest

from registry.brain.learning import Call, ChainRule, learn
from registry.brain.schemas import SearchRecord, ToolRef

pytestmark = pytest.mark.unit

START = datetime(2026, 12, 4, 9, 0, 0, tzinfo=UTC)
RULE = ChainRule(chain_gap_seconds=15, chain_max_searches=5, idle_seconds=30, window_seconds=3600)


def _search(second, search_id, outcome=None):
    return SearchRecord(
        search_id=search_id,
        caller="alice",
        created_at=START + timedelta(seconds=second),
        vector=[1.0],
        outcome=outcome,
    )


def _call(second, tool):
    route, name = tool.split("/")
    return Call(time=START + timedelta(seconds=second), tool=ToolRef(route=f"/{route}", tool=name))


def _by_id(records):
    return {record.search_id: record for record in records}


class TestLearn:
    def test_gives_the_goal_search_the_calls_of_quick_follow_up_searches(self):
        records = [_search(0, "goal"), _search(8, "step")]
        calls = [_call(4, "ledger/reconcile"), _call(12, "ledger/lock_period")]

        learned = _by_id(learn(records, calls, RULE, now=START + timedelta(minutes=5)))

        assert [t.tool for t in learned["goal"].used] == ["reconcile", "lock_period"]
        assert [t.tool for t in learned["step"].used] == ["lock_period"]
        assert learned["goal"].outcome == "succeeded"

    def test_a_pause_before_the_next_search_starts_a_new_goal(self):
        records = [_search(0, "first"), _search(60, "second")]
        calls = [_call(4, "ledger/reconcile"), _call(64, "shop/get_order")]

        learned = _by_id(learn(records, calls, RULE, now=START + timedelta(minutes=5)))

        assert [t.tool for t in learned["first"].used] == ["reconcile"]

    def test_an_idle_gap_ends_the_chain_even_without_a_search(self):
        records = [_search(0, "first")]
        calls = [_call(4, "ledger/reconcile"), _call(50, "shop/get_order")]

        learned = learn(records, calls, RULE, now=START + timedelta(minutes=5))

        assert [t.tool for t in learned[0].used] == ["reconcile"]

    def test_leaves_a_search_open_while_the_caller_is_still_active(self):
        records = [_search(0, "first")]
        calls = [_call(4, "ledger/reconcile")]

        assert learn(records, calls, RULE, now=START + timedelta(seconds=20)) == []

    def test_marks_a_search_with_no_calls_unused_and_skips_learned_ones(self):
        records = [_search(0, "done", outcome="succeeded"), _search(100, "idle")]

        learned = learn(records, [], RULE, now=START + timedelta(minutes=5))

        assert [(r.search_id, r.outcome) for r in learned] == [("idle", "unused")]

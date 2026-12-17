"""Unit tests for scripts/graph/graph_feedback.py."""

from datetime import UTC, datetime, timedelta

import pytest
from graph.graph_feedback import FeedbackStore

from registry.brain.learning import Call
from registry.brain.schemas import ToolRef

pytestmark = pytest.mark.unit

VECTOR: list[float] = [1.0, 0.0]
OTHER: list[float] = [0.0, 1.0]


def _store_with_one_chain(tmp_path) -> tuple[FeedbackStore, str]:
    store = FeedbackStore(tmp_path / "feedback.json")
    search_id = store.record("alice", VECTOR, None, [])
    start = store.records[0].created_at
    calls = [
        Call(time=start + timedelta(seconds=2), tool=ToolRef(route="/crm", tool="find")),
        Call(time=start + timedelta(seconds=4), tool=ToolRef(route="/crm", tool="update")),
    ]
    learned = store.learn("alice", calls, start + timedelta(minutes=5))
    assert learned == 1
    return store, search_id


class TestFeedbackStore:
    """Implicit and explicit feedback become counts, per caller."""

    def test_calls_after_a_search_become_solved_by(self, tmp_path):
        store, _ = _store_with_one_chain(tmp_path)
        boost = store.solved_by("alice", VECTOR, None, [])
        assert boost == {"/crm/find": 1.0, "/crm/update": 1.0}

    def test_feedback_is_kept_per_caller(self, tmp_path):
        store, _ = _store_with_one_chain(tmp_path)
        assert store.solved_by("bob", VECTOR, None, []) == {}

    def test_a_dissimilar_query_gets_no_boost(self, tmp_path):
        store, _ = _store_with_one_chain(tmp_path)
        assert store.solved_by("alice", OTHER, None, []) == {}

    def test_next_links_follow_the_call_order(self, tmp_path):
        store, _ = _store_with_one_chain(tmp_path)
        assert store.next_links("alice") == {"/crm/find": {"/crm/update": 1.0}}

    def test_explicit_unsolved_removes_the_boost_and_links(self, tmp_path):
        store, search_id = _store_with_one_chain(tmp_path)
        assert store.explicit(search_id, solved=False)
        assert store.solved_by("alice", VECTOR, None, []) == {}
        assert store.next_links("alice") == {}

    def test_unknown_search_id_is_refused(self, tmp_path):
        store, _ = _store_with_one_chain(tmp_path)
        assert not store.explicit("gsrch_nope", solved=True)

    def test_store_survives_a_restart(self, tmp_path):
        _store_with_one_chain(tmp_path)
        again = FeedbackStore(tmp_path / "feedback.json")
        assert again.solved_by("alice", VECTOR, None, []) == {"/crm/find": 1.0, "/crm/update": 1.0}

    def test_open_chain_is_not_learned_yet(self, tmp_path):
        store = FeedbackStore(tmp_path / "feedback.json")
        store.record("alice", VECTOR, None, [])
        start = store.records[0].created_at
        calls = [Call(time=start + timedelta(seconds=2), tool=ToolRef(route="/crm", tool="find"))]
        assert store.learn("alice", calls, start + timedelta(seconds=5)) == 0
        assert store.oldest_open("alice") == start
        assert datetime.now(UTC) >= start

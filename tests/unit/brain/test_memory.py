"""Unit tests for registry/brain/memory.py."""

from datetime import UTC, datetime

import pytest

from registry.brain.memory import (
    cosine,
    use_case_cutoff,
    use_case_scores,
    use_case_terms,
    worked_before,
    worked_before_flows,
    worked_before_scored,
)
from registry.brain.schemas import SearchRecord, ToolRef

pytestmark = pytest.mark.unit

GOAL = [1.0, 0.0, 0.0]
NEAR = [0.95, 0.05, 0.0]
OTHER = [0.0, 1.0, 0.0]


def _record(vector, tools, outcome="succeeded", day=1, use_case=None):
    return SearchRecord(
        search_id=f"srch_{day}_{len(tools)}",
        caller="alice",
        created_at=datetime(2026, 12, day, tzinfo=UTC),
        vector=vector,
        use_case_vector=use_case[0] if use_case else None,
        use_case_terms=use_case_terms(use_case[1]) if use_case else [],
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


class TestUseCaseTerms:
    def test_hashes_words_and_ids_and_drops_stopwords(self):
        terms = use_case_terms("Refund the customer C-4471 for order 1182.")

        assert len(terms) == 5
        assert all(len(term) == 16 for term in terms)
        assert "refund" not in terms

    def test_same_word_hashes_the_same(self):
        assert use_case_terms("Refund") == use_case_terms("refund")


class TestUseCaseScores:
    def test_scores_records_without_a_use_case_zero(self):
        records = [_record(GOAL, ["a/one"])]

        assert use_case_scores(records, GOAL, use_case_terms("refund an order")) == [0.0]

    def test_shared_words_raise_the_score_above_meaning_alone(self):
        same_words = _record(GOAL, ["a/one"], use_case=(NEAR, "refund duplicate charge C-4471"))
        other_words = _record(GOAL, ["a/one"], use_case=(NEAR, "book annual leave for E-2207"))
        terms = use_case_terms("refund duplicate charge C-4471")

        same, other = use_case_scores([same_words, other_words], GOAL, terms)

        assert same == pytest.approx((cosine(NEAR, GOAL) + 1.0) / 2)
        assert other == pytest.approx(cosine(NEAR, GOAL) / 2)

    def test_scores_rank_tools_through_worked_before_scored(self):
        records = [
            _record(OTHER, ["billing/refund"], use_case=(GOAL, "refund duplicate charge")),
            _record(GOAL, ["hr/book_leave"], use_case=(OTHER, "book annual leave"), day=2),
        ]
        scores = use_case_scores(records, GOAL, use_case_terms("refund a duplicate charge"))

        entry = worked_before_scored(records, scores, min_score=0.3, min_obs=1, max_tools=8)

        assert [(t.route, t.tool) for t in entry.tools] == [("/billing", "refund")]


class TestUseCaseCutoff:
    RECORDS = [_record(GOAL, ["a/one"], day=1), _record(GOAL, ["a/two"], day=2)]

    def test_follows_the_best_match(self):
        assert use_case_cutoff(self.RECORDS, [0.9, 0.4], lowest=0.3) == pytest.approx(0.63)

    def test_never_goes_below_the_lowest(self):
        assert use_case_cutoff(self.RECORDS, [0.35, 0.1], lowest=0.3) == 0.3

    def test_a_failed_search_does_not_raise_it(self):
        records = [_record(GOAL, ["a/one"], outcome="failed"), self.RECORDS[1]]

        assert use_case_cutoff(records, [1.0, 0.4], lowest=0.3) == 0.3

    def test_no_past_searches(self):
        assert use_case_cutoff([], [], lowest=0.3) == 0.3


def _names(entry):
    return [f"{t.route[1:]}/{t.tool}" for t in entry.tools]


class TestWorkedBeforeFlows:
    def test_keeps_one_task_in_call_order_where_pooling_reorders_it(self):
        records = [
            _record(GOAL, ["hr/list_reports", "pay/get_salary", "files/write_xlsx"], day=1),
            _record(NEAR, ["pay/get_salary", "files/share"], day=2),
        ]
        scores = [1.0, 0.9]

        flows = worked_before_flows(records, scores, 0.5, 1, 8, max_flows=1)
        pooled = worked_before_scored(records, scores, 0.5, 1, 8)

        assert [_names(e) for e in flows] == [
            ["hr/list_reports", "pay/get_salary", "files/write_xlsx"]
        ]
        assert _names(pooled)[0] == "pay/get_salary"

    def test_closest_task_first_and_repeated_calls_once(self):
        records = [
            _record(NEAR, ["hr/book_leave"], day=1),
            _record(GOAL, ["hr/list_reports", "hr/leave", "hr/leave", "files/share"], day=2),
        ]

        flows = worked_before_flows(records, [0.6, 0.95], 0.5, 1, 8, max_flows=2)

        assert [_names(e) for e in flows] == [
            ["hr/list_reports", "hr/leave", "files/share"],
            ["hr/book_leave"],
        ]

    def test_skips_a_task_whose_tools_a_closer_flow_already_holds(self):
        records = [
            _record(GOAL, ["hr/list_reports", "files/write_xlsx", "files/share"], day=1),
            _record(NEAR, ["hr/list_reports", "files/share"], day=2),
        ]

        flows = worked_before_flows(records, [1.0, 0.9], 0.5, 1, 8, max_flows=2)

        assert len(flows) == 1
        assert flows[0].succeeded == 2
        assert flows[0].last_used == "2026-12-02"

    def test_ignores_unused_and_low_scoring_searches_and_honours_min_obs(self):
        records = [
            _record(GOAL, ["ledger/lock_period"], outcome="unused", day=1),
            _record(OTHER, ["billing/refund"], day=2),
            _record(GOAL, ["ledger/trial_balance"], day=3),
        ]

        assert (
            worked_before_flows(records, [1.0, 0.1, 1.0], 0.5, 1, 8, max_flows=2)[0].tools[0].tool
            == "trial_balance"
        )
        assert worked_before_flows(records, [1.0, 0.1, 1.0], 0.5, 2, 8, max_flows=2) == []

    def test_caps_tools_per_flow(self):
        records = [_record(GOAL, ["a/one", "a/two", "a/three"], day=1)]

        flows = worked_before_flows(records, [1.0], 0.5, 1, 2, max_flows=1)

        assert _names(flows[0]) == ["a/one", "a/two"]

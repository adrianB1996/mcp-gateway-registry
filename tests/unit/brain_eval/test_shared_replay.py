"""Tests for the shared use-case replay."""

import json

import pytest
from brain_eval import shared_replay as replay

pytestmark = pytest.mark.unit


def _past(user, tools, round_number=2, held=False, use_case="refund a duplicate charge"):
    return replay.Past(user=user, round=round_number, held_out=held, use_case=use_case, tools=tools)


def _target(user=0, round_number=1, held=False, expected=None, called=None):
    return replay.Target(
        user=user,
        round=round_number,
        held_out=held,
        use_case="refund a duplicate charge",
        expected=expected or ["billing/find", "billing/refund", "mail/send"],
        called=called or ["billing/find"],
    )


class TestLoadRuns:
    def test_each_report_is_one_user_and_tasks_without_a_use_case_are_skipped(self, tmp_path):
        tasks = [
            {
                "round": 1,
                "held_out": False,
                "search_details": [{"use_case": "refund"}],
                "called": ["a/x", "a/x", "a/y"],
                "expected_tools": ["a/x", "a/y"],
            },
            {
                "round": 1,
                "held_out": False,
                "search_details": [{}],
                "called": ["a/x"],
                "expected_tools": ["a/x"],
            },
        ]
        report = tmp_path / "tasks.json"
        report.write_text(json.dumps({"tasks": tasks}), encoding="utf-8")

        pasts, targets = replay.load_runs([str(report), str(report)])

        assert [p.user for p in pasts] == [0, 1]
        assert pasts[0].tools == ["a/x", "a/y"]
        assert len(targets) == 2


class TestOfferedByFloor:
    def test_a_tool_needs_distinct_users_not_repeats(self):
        matched = [
            _past(1, ["billing/find", "billing/refund"]),
            _past(1, ["billing/find", "billing/refund"]),
            _past(2, ["billing/find"]),
        ]

        assert replay.offered_by_floor(matched, 2) == ["billing/find"]
        assert replay.offered_by_floor(matched, 1) == ["billing/find", "billing/refund"]


class TestPools:
    def test_shared_pool_takes_other_users_other_rounds_and_held_out_alike(self):
        pasts = [
            _past(0, ["a/x"]),
            _past(1, ["a/x"], round_number=1),
            _past(1, ["a/y"], round_number=2),
            _past(2, ["a/z"], round_number=3, held=True),
        ]

        repeated = replay._shared_pool(_target(), pasts)
        held = replay._shared_pool(_target(round_number=3, held=True), pasts)

        assert [p.tools for p in repeated] == [["a/y"]]
        assert [p.tools for p in held] == [["a/z"]]


class TestScoreOffer:
    def test_counts_coverage_wrong_tools_and_rescued_misses(self):
        row = replay.score_offer(_target(), ["billing/refund", "billing/find", "crm/note"])

        assert row["coverage"] == pytest.approx(2 / 3)
        assert (row["wrong"], row["missed"], row["rescued"], row["full"]) == (1, 2, 1, 0.0)


class TestNextEdges:
    def test_keeps_edges_seen_twice_at_most_two_per_tool(self):
        pool = [_past(u, ["a/x", "a/y"]) for u in (1, 2)] + [_past(3, ["a/x", "a/z"])]

        assert replay.next_edges(pool) == {"a/x": ["a/y"]}

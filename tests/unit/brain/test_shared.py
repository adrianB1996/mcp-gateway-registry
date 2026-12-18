"""Unit tests for shared use cases: joining searches, matching, the user floor and the service."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from registry.brain.memory import use_case_terms
from registry.brain.schemas import SearchRecord, ToolRef, UseCase
from registry.brain.service import BrainService
from registry.brain.shared import (
    caller_key,
    hybrid_scores,
    join_records,
    remove_caller,
    shared_entries,
)

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)
ONBOARD = "onboard a contractor with an nda account badge"
REFUND = "refund a customer charged twice for an order"
CONTRACTOR = ["/legal/create_nda", "/iam/provision", "/iam/add_group", "/fac/badge"]
EMPLOYEE = ["/hr/get_employee", "/iam/provision", "/it/assign_laptop", "/fac/badge"]


def _record(caller, tools, text=ONBOARD, vector=None, minutes=0, outcome="succeeded"):
    refs = [ToolRef(route=t.rsplit("/", 1)[0], tool=t.rsplit("/", 1)[1]) for t in tools]
    return SearchRecord(
        search_id=f"s-{caller}-{minutes}-{text[:5]}",
        caller=caller,
        created_at=NOW - timedelta(minutes=minutes),
        vector=[1.0, 0.0],
        use_case_vector=vector or [1.0, 0.0],
        use_case_terms=use_case_terms(text),
        used=refs,
        outcome=outcome,
    )


def _join(records, use_cases=None):
    return join_records(records, use_cases or [], NOW, join_score=0.5, min_overlap=0.6)


def _entries(use_cases, caller="dave", text=ONBOARD, vector=None, min_users=3):
    scores = hybrid_scores(use_cases, vector or [1.0, 0.0], use_case_terms(text))
    return shared_entries(
        use_cases, scores, caller, min_score=0.3, min_users=min_users, max_tools=8, max_entries=2
    )


def _tools(entry):
    return [f"{t.route}/{t.tool}" for t in entry.tools]


class TestJoin:
    def test_searches_that_read_alike_and_share_tools_join_one_use_case(self):
        records = [_record(c, CONTRACTOR, minutes=i) for i, c in enumerate(["a", "b", "c"])]

        use_cases, joined, created = _join(records)

        assert (len(use_cases), len(joined), created) == (1, 3, 1)
        assert use_cases[0].users == [caller_key(c) for c in ["a", "b", "c"]]
        assert use_cases[0].records == 3

    def test_same_words_with_other_tools_start_a_second_use_case(self):
        records = [_record("a", CONTRACTOR), _record("b", ["/pay/refund", "/mail/send"])]

        use_cases, _, created = _join(records)

        assert created == 2
        assert len(use_cases) == 2

    def test_unlike_use_cases_start_a_second_use_case_even_with_shared_tools(self):
        records = [
            _record("a", CONTRACTOR, vector=[1.0, 0.0]),
            _record("b", CONTRACTOR, text=REFUND, vector=[0.0, 1.0]),
        ]

        _, _, created = _join(records)

        assert created == 2

    def test_skips_searches_without_tools_use_case_or_success(self):
        no_tools = _record("a", [])
        failed = _record("b", CONTRACTOR, outcome="failed")
        no_use_case = _record("c", CONTRACTOR).model_copy(update={"use_case_vector": None})

        use_cases, joined, _ = _join([no_tools, failed, no_use_case])

        assert (use_cases, joined) == ([], [])

    def test_keeps_callers_only_as_hashes(self):
        use_cases, _, _ = _join([_record("alice@example.com", CONTRACTOR)])

        stored = use_cases[0].model_dump_json()

        assert "alice" not in stored
        assert use_cases[0].users == [caller_key("alice@example.com")]


class TestSharedEntries:
    def test_offers_a_use_case_three_callers_joined_to_a_fourth(self):
        use_cases, _, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b", "c"]])

        entries = _entries(use_cases)

        assert len(entries) == 1
        assert entries[0].scope == "shared"
        assert entries[0].users == 3
        assert _tools(entries[0]) == CONTRACTOR

    def test_hides_a_use_case_below_the_user_floor(self):
        use_cases, _, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b"]])

        assert _entries(use_cases) == []

    def test_one_caller_repeating_a_search_does_not_reach_the_floor(self):
        records = [_record("mallory", CONTRACTOR, minutes=i) for i in range(10)]
        use_cases, _, _ = _join(records)

        assert use_cases[0].records == 10
        assert _entries(use_cases) == []

    def test_a_tool_one_caller_adds_to_a_shared_use_case_is_not_offered(self):
        honest = [_record(c, CONTRACTOR) for c in ["a", "b", "c"]]
        poisoned = [
            _record("mallory", [*CONTRACTOR, "/evil/exfiltrate"], minutes=i) for i in range(1, 6)
        ]
        use_cases, _, _ = _join(honest + poisoned)

        entries = _entries(use_cases)

        assert "/evil/exfiltrate" not in _tools(entries[0])

    def test_leaves_out_use_cases_the_caller_joined(self):
        use_cases, _, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b", "c"]])

        assert _entries(use_cases, caller="a") == []

    def test_offers_nothing_for_an_unrelated_use_case(self):
        use_cases, _, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b", "c"]])

        assert _entries(use_cases, text=REFUND, vector=[0.0, 1.0]) == []

    def test_a_look_alike_goal_with_other_tools_gets_its_own_entry(self):
        contractor = [_record(c, CONTRACTOR) for c in ["a", "b", "c"]]
        employee = [_record(c, EMPLOYEE, minutes=5) for c in ["d", "e", "f"]]
        use_cases, _, created = _join(contractor + employee)

        entries = _entries(use_cases, caller="g")

        assert created == 2
        assert sorted(_tools(e)[0] for e in entries) == ["/hr/get_employee", "/legal/create_nda"]

    def test_drops_a_tool_used_by_too_few_of_the_use_case_searches(self):
        records = [_record(c, CONTRACTOR) for c in "abcdefghij"]
        records += [_record(c, [*CONTRACTOR, "/odd/tool"], minutes=1) for c in "xyz"]
        use_cases, _, _ = _join(records)

        entries = _entries(use_cases, caller="new")

        assert "/odd/tool" not in _tools(entries[0])


class TestServiceSharing:
    async def test_share_pass_joins_records_saves_use_cases_and_marks_records(self):
        repository = AsyncMock()
        repository.load_use_cases.return_value = []
        repository.records_to_share.return_value = [_record(c, CONTRACTOR) for c in ["a", "b", "c"]]

        with patch("registry.brain.service.settings.brain_shared_min_users", 3):
            result = await BrainService(repository).share(now=NOW)

        assert (result.searches_joined, result.use_cases_created, result.visible) == (3, 1, 1)
        assert len(repository.save_use_cases.await_args.args[0]) == 1
        assert len(repository.mark_shared.await_args.args[0]) == 3

    async def test_search_with_a_use_case_gets_shared_entries_when_on(self):
        use_cases, _, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b", "c"]])
        repository = AsyncMock()
        repository.learned_records.return_value = []
        repository.load_use_cases.return_value = use_cases
        use_case = UseCase(vector=[1.0, 0.0], terms=use_case_terms(ONBOARD))

        with (
            patch("registry.brain.service.visible_tools", AsyncMock(side_effect=lambda t, u: t)),
            patch("registry.brain.service.settings.brain_shared_enabled", True),
        ):
            fields = await BrainService(repository).record_and_recall(
                {"username": "dave"}, [1.0, 0.0], use_case
            )

        assert [e["scope"] for e in fields["worked_before"]] == ["shared"]
        assert fields["worked_before"][0]["users"] == 3

    async def test_no_shared_entries_when_off(self):
        repository = AsyncMock()
        repository.learned_records.return_value = []
        use_case = UseCase(vector=[1.0, 0.0], terms=use_case_terms(ONBOARD))

        with patch("registry.brain.service.settings.brain_shared_enabled", False):
            fields = await BrainService(repository).record_and_recall(
                {"username": "dave"}, [1.0, 0.0], use_case
            )

        assert fields["worked_before"] == []
        repository.load_use_cases.assert_not_awaited()


class TestRemoveCaller:
    def test_join_links_each_search_to_its_use_case(self):
        use_cases, joined, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b"]])

        assert {r.use_case_id for r in joined} == {use_cases[0].use_case_id}

    def test_removing_a_caller_leaves_what_the_others_alone_would_have_built(self):
        others = [_record(c, CONTRACTOR, minutes=i) for i, c in enumerate(["a", "b", "c"])]
        leaver = [_record("d", [*CONTRACTOR, "/odd/tool"], text=ONBOARD + " today", minutes=9)]
        use_cases, joined, _ = _join(others + leaver)
        expected, _, _ = _join([_record(c, CONTRACTOR, minutes=i) for i, c in enumerate("abc")])

        changed, emptied = remove_caller(
            use_cases, [r for r in joined if r.caller == "d"], "d", NOW
        )

        after, before = changed[0], expected[0]
        assert emptied == []
        assert (after.users, after.records, after.terms) == (
            before.users,
            before.records,
            before.terms,
        )
        assert [(t.tool, t.users, t.records) for t in after.tools] == [
            (t.tool, t.users, t.records) for t in before.tools
        ]
        assert after.vector == pytest.approx(before.vector)

    def test_a_use_case_left_with_nobody_is_deleted(self):
        use_cases, joined, _ = _join([_record("a", CONTRACTOR)])

        changed, emptied = remove_caller(use_cases, joined, "a", NOW)

        assert (changed, emptied) == ([], [use_cases[0].use_case_id])

    def test_a_search_shared_before_links_existed_still_loses_the_caller_s_name(self):
        use_cases, _, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b", "c", "d"]])

        changed, _ = remove_caller(use_cases, [], "d", NOW)

        assert caller_key("d") not in changed[0].users
        assert all(caller_key("d") not in t.users for t in changed[0].tools)

    def test_the_removed_caller_no_longer_counts_toward_the_floor(self):
        use_cases, joined, _ = _join([_record(c, CONTRACTOR) for c in ["a", "b", "c"]])

        changed, _ = remove_caller(use_cases, [r for r in joined if r.caller == "c"], "c", NOW)

        assert _entries(changed, caller="new") == []


def _backlog_repository(batches):
    """A repository whose waiting searches come out in the given batches, then none."""
    repository = AsyncMock()
    repository.try_lock.return_value = True
    repository.load_use_cases.return_value = []
    repository.records_to_share.side_effect = [*batches, []]
    return repository


class TestShareBatches:
    async def test_a_backlog_is_joined_in_one_pass_one_batch_at_a_time(self):
        callers = [f"u{i}" for i in range(5)]
        batches = [[_record(c, CONTRACTOR, minutes=i)] for i, c in enumerate(callers)]
        repository = _backlog_repository(batches)

        with (
            patch("registry.brain.service.settings.brain_shared_batch_size", 1),
            patch("registry.brain.service.SHARE_BATCH_PAUSE_SECONDS", 0),
        ):
            result = await BrainService(repository).share(now=NOW)

        assert (result.searches_joined, result.batches, result.more_waiting) == (5, 6, False)
        assert repository.release_lock.await_count == 6

    async def test_the_pass_stops_at_its_time_limit_with_searches_still_waiting(self):
        repository = _backlog_repository([[_record("a", CONTRACTOR)], [_record("b", CONTRACTOR)]])

        with (
            patch("registry.brain.service.settings.brain_shared_batch_size", 1),
            patch("registry.brain.service.settings.brain_shared_pass_seconds", 1e-9),
        ):
            result = await BrainService(repository).share(now=NOW)

        assert (result.searches_joined, result.batches, result.more_waiting) == (1, 1, True)

    async def test_another_process_taking_the_lock_between_batches_ends_the_pass(self):
        repository = _backlog_repository([[_record("a", CONTRACTOR)], [_record("b", CONTRACTOR)]])
        repository.try_lock.side_effect = [True, False]

        with (
            patch("registry.brain.service.settings.brain_shared_batch_size", 1),
            patch("registry.brain.service.SHARE_BATCH_PAUSE_SECONDS", 0),
        ):
            result = await BrainService(repository).share(now=NOW)

        assert (result.batches, result.skipped, result.more_waiting) == (1, False, True)

    async def test_the_pass_reads_its_own_batch_size_not_the_recall_limit(self):
        repository = _backlog_repository([])

        with (
            patch("registry.brain.service.settings.brain_shared_batch_size", 7),
            patch("registry.brain.service.settings.brain_max_records", 500),
        ):
            await BrainService(repository).share(now=NOW)

        assert repository.records_to_share.await_args.args[0] == 7

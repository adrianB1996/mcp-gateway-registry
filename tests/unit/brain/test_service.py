"""Unit tests for the brain service's learning pass and the access adapter."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from registry.brain import access
from registry.brain.learning import Call
from registry.brain.memory import use_case_terms
from registry.brain.schemas import SearchRecord, ToolRef, UseCase
from registry.brain.service import BrainBusyError, BrainService

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 4, 12, 0, 0, tzinfo=UTC)


def _record(minutes_ago, search_id, vector=None, used=None, outcome=None):
    return SearchRecord(
        search_id=search_id,
        caller="alice",
        created_at=NOW - timedelta(minutes=minutes_ago),
        vector=vector or [1.0, 0.0],
        used=used or [],
        outcome=outcome,
    )


class TestLearnPass:
    async def test_learns_each_caller_s_closed_searches_and_saves_them(self):
        search = _record(10, "s1")
        repository = AsyncMock()
        repository.callers_to_learn.return_value = {"alice": search.created_at}
        repository.records_since.return_value = [search]
        repository.audit_calls.return_value = [
            Call(time=search.created_at + timedelta(seconds=5), tool=ToolRef(route="/a", tool="x"))
        ]

        result = await BrainService(repository).learn(now=NOW)

        assert (result.callers, result.searches_learned, result.succeeded) == (1, 1, 1)
        saved = repository.save_learned.await_args.args[0]
        assert saved[0].used == [ToolRef(route="/a", tool="x")]

    async def test_recalls_tools_two_similar_past_searches_led_to(self):
        used = [ToolRef(route="/ledger", tool="lock_period")]
        repository = AsyncMock()
        repository.learned_records.return_value = [
            _record(60, "s1", used=used, outcome="succeeded"),
            _record(30, "s2", used=used, outcome="succeeded"),
        ]
        with patch("registry.brain.service.visible_tools", AsyncMock(side_effect=lambda t, u: t)):
            fields = await BrainService(repository).record_and_recall(
                {"username": "alice"}, [1.0, 0.0]
            )

        assert fields["worked_before"][0]["tools"] == [{"route": "/ledger", "tool": "lock_period"}]
        assert fields["worked_before"][0]["succeeded"] == 2

    async def test_returns_separate_ordered_flows_when_max_flows_is_set(self):
        flow = [ToolRef(route="/hr", tool="list_reports"), ToolRef(route="/files", tool="share")]
        other = [ToolRef(route="/hr", tool="book_leave")]
        repository = AsyncMock()
        repository.learned_records.return_value = [
            _record(60, "s1", used=flow, outcome="succeeded"),
            _record(30, "s2", vector=[0.8, 0.6], used=other, outcome="succeeded"),
        ]
        with (
            patch("registry.brain.service.visible_tools", AsyncMock(side_effect=lambda t, u: t)),
            patch("registry.brain.service.settings.brain_max_flows", 2),
        ):
            fields = await BrainService(repository).record_and_recall(
                {"username": "alice"}, [1.0, 0.0]
            )

        assert [e["tools"] for e in fields["worked_before"]] == [
            [{"route": "/hr", "tool": "list_reports"}, {"route": "/files", "tool": "share"}],
            [{"route": "/hr", "tool": "book_leave"}],
        ]

    async def test_drops_the_entry_when_no_remembered_tool_is_visible(self):
        used = [ToolRef(route="/ledger", tool="lock_period")]
        repository = AsyncMock()
        repository.learned_records.return_value = [
            _record(60, "s1", used=used, outcome="succeeded"),
            _record(30, "s2", used=used, outcome="succeeded"),
        ]
        with patch("registry.brain.service.visible_tools", AsyncMock(return_value=[])):
            fields = await BrainService(repository).record_and_recall(
                {"username": "alice"}, [1.0, 0.0]
            )

        assert fields["worked_before"] == []


class TestVisibleTools:
    async def test_keeps_only_tools_on_visible_enabled_servers(self):
        service = AsyncMock()
        service.get_server_info.side_effect = lambda path: (
            {"server_name": "Ledger", "tool_list": [{"name": "lock_period"}]}
            if path == "/ledger"
            else None
        )
        service.is_service_enabled.return_value = True
        with (
            patch.object(access, "server_service", service),
            patch.object(access, "user_can_access_server", AsyncMock(return_value=True)),
            patch.object(access, "hide_blocked_tools", AsyncMock(side_effect=lambda p, t: t)),
            patch.object(access, "tool_allowed_for_user", return_value=True),
        ):
            kept = await access.visible_tools(
                [
                    ToolRef(route="/ledger", tool="lock_period"),
                    ToolRef(route="/ledger", tool="deleted_tool"),
                    ToolRef(route="/gone", tool="x"),
                ],
                {"username": "alice"},
            )

        assert kept == [ToolRef(route="/ledger", tool="lock_period")]

    async def test_hides_every_tool_of_a_server_the_caller_cannot_see(self):
        service = AsyncMock()
        service.get_server_info.return_value = {
            "server_name": "Ledger",
            "tool_list": [{"name": "x"}],
        }
        service.is_service_enabled.return_value = True
        with (
            patch.object(access, "server_service", service),
            patch.object(access, "user_can_access_server", AsyncMock(return_value=False)),
        ):
            kept = await access.visible_tools([ToolRef(route="/ledger", tool="x")], {})

        assert kept == []


class TestUseCaseRecall:
    async def test_matches_past_use_cases_and_stores_the_new_one(self):
        refund = SearchRecord(
            search_id="s1",
            caller="alice",
            created_at=NOW - timedelta(minutes=60),
            vector=[0.0, 1.0],
            use_case_vector=[1.0, 0.0],
            use_case_terms=use_case_terms("refund a duplicate charge"),
            used=[ToolRef(route="/billing", tool="refund")],
            outcome="succeeded",
        )
        no_use_case = _record(
            30, "s2", vector=[1.0, 0.0], used=[ToolRef(route="/hr", tool="x")], outcome="succeeded"
        )
        repository = AsyncMock()
        repository.learned_records.return_value = [refund, no_use_case]
        use_case = UseCase(vector=[1.0, 0.0], terms=use_case_terms("refund duplicate charge"))
        with patch("registry.brain.service.visible_tools", AsyncMock(side_effect=lambda t, u: t)):
            fields = await BrainService(repository).record_and_recall(
                {"username": "alice"}, [1.0, 0.0], use_case
            )

        assert fields["worked_before"][0]["tools"] == [{"route": "/billing", "tool": "refund"}]
        stored = repository.insert.await_args.args[0]
        assert stored.use_case_vector == [1.0, 0.0]
        assert stored.use_case_terms == use_case.terms

    async def test_a_close_match_leaves_out_weak_ones(self):
        def past(search_id, vector, words, tool):
            record = _record(60, search_id, used=[tool], outcome="succeeded")
            terms = use_case_terms(words)
            return record.model_copy(update={"use_case_vector": vector, "use_case_terms": terms})

        refund = ToolRef(route="/billing", tool="refund")
        repository = AsyncMock()
        # The second scores 0.35: enough on its own, too little next to the first.
        repository.learned_records.return_value = [
            past("s1", [1.0, 0.0], "refund a duplicate charge", refund),
            past("s2", [0.7, 0.714], "book annual leave", ToolRef(route="/hr", tool="book")),
        ]
        use_case = UseCase(vector=[1.0, 0.0], terms=use_case_terms("refund duplicate charge"))
        with patch("registry.brain.service.visible_tools", AsyncMock(side_effect=lambda t, u: t)):
            fields = await BrainService(repository).record_and_recall(
                {"username": "alice"}, [1.0, 0.0], use_case
            )

        assert fields["worked_before"][0]["tools"] == [{"route": "/billing", "tool": "refund"}]


def _locked_repository(free: bool) -> AsyncMock:
    repository = AsyncMock()
    repository.try_lock.return_value = free
    repository.use_cases_with_user.return_value = []
    repository.shared_records.return_value = []
    repository.delete_caller.return_value = 4
    return repository


class TestPassLock:
    async def test_learning_is_skipped_while_another_process_holds_the_lock(self):
        repository = _locked_repository(free=False)

        result = await BrainService(repository).learn()

        assert result.skipped is True
        repository.callers_to_learn.assert_not_awaited()
        repository.release_lock.assert_not_awaited()

    async def test_share_is_skipped_while_another_process_holds_the_lock(self):
        repository = _locked_repository(free=False)

        result = await BrainService(repository).share()

        assert result.skipped is True
        repository.records_to_share.assert_not_awaited()

    async def test_a_pass_releases_the_lock_when_it_ends(self):
        repository = _locked_repository(free=True)
        repository.callers_to_learn.return_value = {}

        result = await BrainService(repository).learn()

        assert result.skipped is False
        repository.release_lock.assert_awaited_once()

    async def test_deletion_takes_the_caller_out_of_shared_use_cases_under_the_lock(self):
        repository = _locked_repository(free=True)

        deleted = await BrainService(repository).delete_history({"username": "alice"})

        assert deleted == 4
        repository.use_cases_with_user.assert_awaited_once()
        repository.save_use_cases.assert_awaited_once()
        repository.release_lock.assert_awaited_once()

    async def test_deletion_gives_up_and_deletes_nothing_when_the_lock_stays_held(self):
        repository = _locked_repository(free=False)

        with (
            patch("registry.brain.service.settings.brain_delete_wait_seconds", 0.0),
            pytest.raises(BrainBusyError),
        ):
            await BrainService(repository).delete_history({"username": "alice"})

        repository.delete_caller.assert_not_awaited()

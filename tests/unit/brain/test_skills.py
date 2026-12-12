"""Unit tests for links from a skill's steps to tools: pure logic, service and hook."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import pytest

from registry.brain import hooks
from registry.brain.learning import Call
from registry.brain.schemas import SearchRecord, SkillLinks, SkillRead, SkillStep, ToolRef
from registry.brain.service import BrainService
from registry.brain.skills import (
    AuditRead,
    best_skill,
    content_hash,
    reads_with_calls,
    skill_steps,
    tools_used_with,
)

pytestmark = pytest.mark.unit

NOW = datetime(2026, 12, 11, 12, 0, 0, tzinfo=UTC)
BODY = (
    "---\nname: month-end-close\ndescription: Close the month.\n---\n\n# Month-end close\n"
    "1. Reconcile every bank account.\n2. Run a trial balance, then lock the period.\n"
)


def _ref(tool, route="/ledger"):
    return ToolRef(route=route, tool=tool)


def _read(caller, tools, request_id=None):
    return SkillRead(
        request_id=request_id or f"{caller}-{len(tools)}-{tools[0].tool if tools else 'none'}",
        caller=caller,
        skill_path="/skills/month-end-close",
        read_at=NOW,
        tools=tools,
    )


def _pass_through(tools, user_context):
    return tools


class TestSkillSteps:
    def test_frontmatter_headings_and_numbers_go_and_clauses_split(self):
        assert skill_steps(BODY, max_steps=12) == [
            "Reconcile every bank account",
            "Run a trial balance",
            "lock the period",
        ]

    def test_steps_are_capped(self):
        assert skill_steps(BODY, max_steps=1) == ["Reconcile every bank account"]

    def test_hash_changes_with_the_text(self):
        assert content_hash(BODY) != content_hash(BODY + " ")


class TestReadsWithCalls:
    def test_a_read_keeps_calls_until_the_next_read(self):
        first = AuditRead("r1", "/skills/a", NOW)
        second = AuditRead("r2", "/skills/b", NOW + timedelta(seconds=20))
        calls = [
            Call(time=NOW + timedelta(seconds=5), tool=_ref("x")),
            Call(time=NOW + timedelta(seconds=25), tool=_ref("y")),
        ]

        out = reads_with_calls([first, second], calls, 30, 3600, NOW + timedelta(minutes=5))

        assert [(read.request_id, [t.tool for t in tools]) for read, tools in out] == [
            ("r1", ["x"]),
            ("r2", ["y"]),
        ]

    def test_a_read_still_inside_its_idle_gap_waits(self):
        read = AuditRead("r1", "/skills/a", NOW)
        calls = [Call(time=NOW + timedelta(seconds=5), tool=_ref("x"))]

        assert reads_with_calls([read], calls, 30, 3600, NOW + timedelta(seconds=10)) == []

    def test_an_idle_gap_ends_the_read(self):
        read = AuditRead("r1", "/skills/a", NOW)
        calls = [
            Call(time=NOW + timedelta(seconds=5), tool=_ref("x")),
            Call(time=NOW + timedelta(seconds=100), tool=_ref("later")),
        ]

        out = reads_with_calls([read], calls, 30, 3600, NOW + timedelta(seconds=200))

        assert [t.tool for t in out[0][1]] == ["x"]


class TestToolsUsedWith:
    def test_own_tools_need_a_share_of_own_reads(self):
        reads = [
            _read("alice", [_ref("x"), _ref("y")], "1"),
            _read("alice", [_ref("x")], "2"),
            _read("alice", [_ref("x")], "3"),
            _read("alice", [_ref("x")], "4"),
        ]

        own, shared = tools_used_with(reads, "alice", 0.33, 3, include_shared=True)

        assert own == [_ref("x")]
        assert shared == []

    def test_shared_tools_need_enough_other_callers_and_skip_own(self):
        reads = [_read(name, [_ref("x"), _ref("z")], name) for name in ("bob", "carol", "dan")]
        reads += [_read("eve", [_ref("w")], "eve"), _read("alice", [_ref("x")], "alice")]

        own, shared = tools_used_with(reads, "alice", 0.33, 3, include_shared=True)

        assert own == [_ref("x")]
        assert [(t.tool, t.users) for t in shared] == [("z", 3)]

    def test_no_shared_tools_unless_sharing_is_on(self):
        reads = [_read(name, [_ref("z")], name) for name in ("bob", "carol", "dan")]

        assert tools_used_with(reads, "alice", 0.33, 3, include_shared=False) == ([], [])


class TestBestSkill:
    def test_the_skill_using_most_tools_wins_above_the_minimum(self):
        links = [
            SkillLinks(
                skill_path="/skills/a",
                content_hash="h",
                steps=[SkillStep(step="s", tool=_ref("x")), SkillStep(step="t", tool=_ref("y"))],
                created_at=NOW,
            ),
            SkillLinks(
                skill_path="/skills/b",
                content_hash="h",
                steps=[SkillStep(step="s", tool=_ref("x"))],
                created_at=NOW,
            ),
        ]

        assert best_skill([_ref("x"), _ref("y")], links, 2) == ("/skills/a", 2)
        assert best_skill([_ref("x")], links, 2) is None


class TestStepTools:
    async def test_steps_are_searched_once_and_unseen_tools_dropped(self):
        repository = AsyncMock()
        repository.skill_links.return_value = None
        search_repo = AsyncMock()
        search_repo.search.side_effect = [
            {
                "tools": [
                    {"server_path": "/airegistry-tools", "tool_name": "list_skills"},
                    {"server_path": "/bank", "tool_name": "reconcile_account"},
                ]
            },
            {"tools": [{"server_path": "/ledger", "tool_name": "trial_balance"}]},
            {"tools": [{"server_path": "/ledger", "tool_name": "lock_period"}]},
        ]
        hidden = AsyncMock(
            side_effect=lambda tools, user: [t for t in tools if t.tool != "lock_period"]
        )
        with patch("registry.brain.service.visible_tools", hidden):
            view = await BrainService(repository).step_tools(
                {"username": "alice"},
                "/skills/month-end-close",
                "Close the month.",
                BODY,
                search_repo,
                learned=False,
            )

        assert view["steps"] == [
            {
                "step": "Reconcile every bank account",
                "tool": {"route": "/bank", "tool": "reconcile_account"},
            },
            {"step": "Run a trial balance", "tool": {"route": "/ledger", "tool": "trial_balance"}},
            {"step": "lock the period"},
        ]
        assert search_repo.search.await_args_list[0].kwargs["query"] == (
            "Close the month. Reconcile every bank account"
        )
        repository.save_skill_links.assert_awaited_once()

    async def test_stored_links_for_the_same_text_are_reused_and_own_tools_added(self):
        repository = AsyncMock()
        repository.skill_links.return_value = SkillLinks(
            skill_path="/skills/month-end-close",
            content_hash=content_hash(BODY),
            steps=[SkillStep(step="Run a trial balance", tool=_ref("trial_balance"))],
            created_at=NOW,
        )
        repository.skill_reads.return_value = [_read("alice", [_ref("lock_period")], "1")]
        search_repo = AsyncMock()
        with patch("registry.brain.service.visible_tools", AsyncMock(side_effect=_pass_through)):
            view = await BrainService(repository).step_tools(
                {"username": "alice"},
                "/skills/month-end-close",
                "",
                BODY,
                search_repo,
                learned=True,
            )

        search_repo.search.assert_not_awaited()
        assert view["you_used"] == [{"route": "/ledger", "tool": "lock_period"}]


class TestLearnSkillReads:
    async def test_the_learning_pass_stores_closed_skill_reads(self):
        search = SearchRecord(
            search_id="s1", caller="alice", created_at=NOW - timedelta(minutes=10), vector=[1.0]
        )
        read_time = search.created_at + timedelta(seconds=2)
        repository = AsyncMock()
        repository.callers_to_learn.return_value = {"alice": search.created_at}
        repository.records_since.return_value = [search]
        repository.audit_calls.return_value = [
            Call(time=read_time + timedelta(seconds=3), tool=_ref("trial_balance"))
        ]
        repository.audit_skill_reads.return_value = [
            AuditRead("req-1", "/skills/month-end-close", read_time)
        ]
        with patch("registry.brain.service.settings.brain_skill_links_enabled", True):
            result = await BrainService(repository).learn(now=NOW)

        saved = repository.save_skill_reads.await_args.args[0]
        assert result.skill_reads == 1
        assert (saved[0].request_id, saved[0].tools) == ("req-1", [_ref("trial_balance")])


class TestNameSkills:
    async def test_a_worked_before_entry_names_a_visible_skill_using_its_tools(self):
        used = [_ref("trial_balance"), _ref("lock_period")]
        repository = AsyncMock()
        repository.learned_records.return_value = [
            SearchRecord(
                search_id="s1",
                caller="alice",
                created_at=NOW,
                vector=[1.0, 0.0],
                used=used,
                outcome="succeeded",
            )
        ]
        repository.all_skill_links.return_value = [
            SkillLinks(
                skill_path="/skills/month-end-close",
                content_hash="h",
                steps=[SkillStep(step=t.tool, tool=t) for t in used],
                created_at=NOW,
            )
        ]
        with (
            patch("registry.brain.service.visible_tools", AsyncMock(side_effect=_pass_through)),
            patch("registry.brain.service.visible_skill", AsyncMock(return_value=True)),
            patch("registry.brain.service.settings.brain_skill_links_enabled", True),
        ):
            fields = await BrainService(repository).record_and_recall(
                {"username": "alice"}, [1.0, 0.0]
            )

        assert fields["worked_before"][0]["skill"] == "month-end-close"

    async def test_a_skill_the_caller_cannot_see_is_not_named(self):
        used = [_ref("trial_balance"), _ref("lock_period")]
        repository = AsyncMock()
        repository.learned_records.return_value = [
            SearchRecord(
                search_id="s1",
                caller="alice",
                created_at=NOW,
                vector=[1.0, 0.0],
                used=used,
                outcome="succeeded",
            )
        ]
        repository.all_skill_links.return_value = [
            SkillLinks(
                skill_path="/skills/private",
                content_hash="h",
                steps=[SkillStep(step=t.tool, tool=t) for t in used],
                created_at=NOW,
            )
        ]
        with (
            patch("registry.brain.service.visible_tools", AsyncMock(side_effect=_pass_through)),
            patch("registry.brain.service.visible_skill", AsyncMock(return_value=False)),
            patch("registry.brain.service.settings.brain_skill_links_enabled", True),
        ):
            fields = await BrainService(repository).record_and_recall(
                {"username": "alice"}, [1.0, 0.0]
            )

        assert "skill" not in fields["worked_before"][0]


class TestOnSkillRead:
    async def test_off_by_default(self):
        assert await hooks.on_skill_read({"username": "alice"}, "/skills/a", "", BODY) == {}

    async def test_fails_open(self):
        service = AsyncMock()
        service.step_tools.side_effect = RuntimeError("boom")
        with (
            patch("registry.brain.hooks.skill_links_active", return_value=True),
            patch("registry.brain.hooks.get_brain_service", return_value=service),
            patch("registry.repositories.factory.get_search_repository", return_value=AsyncMock()),
        ):
            assert await hooks.on_skill_read({"username": "alice"}, "/skills/a", "", BODY) == {}

    async def test_returns_step_tools_when_on(self):
        service = AsyncMock()
        service.step_tools.return_value = {"steps": [{"step": "Run a trial balance"}]}
        with (
            patch("registry.brain.hooks.skill_links_active", return_value=True),
            patch("registry.brain.hooks.get_brain_service", return_value=service),
            patch("registry.repositories.factory.get_search_repository", return_value=AsyncMock()),
        ):
            fields = await hooks.on_skill_read({"username": "alice"}, "/skills/a", "", BODY)

        assert fields == {"step_tools": {"steps": [{"step": "Run a trial balance"}]}}


class TestAuditRead:
    def test_skill_md_reads_count_and_companion_resource_reads_do_not(self):
        from registry.brain.repository import _audit_read

        doc = {
            "timestamp": NOW,
            "request_id": "q1",
            "request": {"path": "/api/skills/month-end-close/content", "query_params": {}},
        }
        resource = {**doc, "request": {**doc["request"], "query_params": {"resource": "a.md"}}}

        read = _audit_read(doc)

        assert (read.request_id, read.skill_path) == ("q1", "/skills/month-end-close")
        assert _audit_read(resource) is None

"""Unit tests for scripts/brain_eval/graph_links.py."""

import pytest
from brain_eval.graph_links import (
    MAX_SHARED_TOOLS,
    ToolInfo,
    build_links,
    combine,
    expand,
    expand_by_goal,
    link_groups,
    link_scores,
    score_task,
)

pytestmark = pytest.mark.unit


def _tool(tool_id: str, text: str = "", params: list[str] | None = None, read_only: bool = True):
    return ToolInfo(
        id=tool_id,
        server=tool_id.split("/")[0],
        text=text or tool_id,
        params=params or [],
        read_only=read_only,
    )


@pytest.fixture
def ledger_tools() -> list[ToolInfo]:
    return [
        _tool("ledger/trial_balance", "Trial balance for an accounting period", ["period"]),
        _tool("ledger/lock_period", "Lock an accounting period", ["period"], read_only=False),
        _tool("close/reconcile", "Reconcile a bank account for a period", ["period", "account"]),
        _tool("shop/get_order", "Get an order", ["order_id"]),
    ]


class TestBuildLinks:
    def test_links_tools_on_the_same_server(self, ledger_tools):
        links = build_links("server", ledger_tools)

        assert set(links["ledger/trial_balance"]) == {"ledger/lock_period"}
        assert "shop/get_order" not in links

    def test_links_tools_that_share_a_parameter_across_servers(self, ledger_tools):
        links = build_links("params", ledger_tools)

        assert set(links["close/reconcile"]) == {"ledger/trial_balance", "ledger/lock_period"}

    def test_ignores_a_parameter_too_many_tools_share(self):
        tools = [_tool(f"s{n}/t", params=["query"]) for n in range(MAX_SHARED_TOOLS + 1)]

        assert build_links("params", tools) == {}

    def test_links_by_shared_uncommon_words(self, ledger_tools):
        links = build_links("words", ledger_tools)

        assert "ledger/lock_period" in links["ledger/trial_balance"]

    def test_links_by_extracted_entities_ignoring_case(self, ledger_tools):
        entities = {
            "ledger/trial_balance": ["Accounting period"],
            "close/reconcile": ["accounting period"],
        }

        links = build_links("entities", ledger_tools, entities=entities)

        assert set(links) == {"ledger/trial_balance", "close/reconcile"}

    def test_links_tools_a_skill_declares_together(self, ledger_tools):
        links = build_links("skills", ledger_tools, skill_tools=[["a/x", "b/y"], ["a/x", "b/y"]])

        assert links["a/x"] == {"b/y": 2.0}

    def test_rejects_an_unknown_kind(self, ledger_tools):
        with pytest.raises(ValueError, match="Unknown link kind"):
            build_links("use", ledger_tools)


class TestExpand:
    def test_adds_linked_tools_not_already_shown_best_first(self):
        links = {"a": {"b": 1.0, "c": 3.0}, "b": {"d": 1.0}}

        assert expand(["a", "b"], links, limit=5) == ["c", "d"]

    def test_weights_the_first_result_s_links_more(self):
        links = {"a": {"x": 1.0}, "b": {"y": 1.5}}

        assert expand(["a", "b"], links, limit=1) == ["x"]

    def test_adds_remembered_tools_up_to_the_limit(self):
        assert expand_by_goal(["a"], ["a", "b", "c"], limit=1) == ["b"]


class TestCombine:
    def test_link_groups_links_every_pair_in_a_chain(self):
        links = link_groups([["a", "b", "a"], ["b", "c"]])

        assert links["a"] == {"b": 1.0}
        assert links["b"] == {"a": 1.0, "c": 1.0}

    def test_link_scores_skip_tools_already_shown(self):
        assert link_scores(["a", "b"], {"a": {"b": 1.0, "c": 2.0}}) == {"c": 2.0}

    def test_scales_each_kind_by_its_best_score_before_summing(self):
        scored = {"params": {"x": 100.0, "y": 50.0}, "follows": {"y": 1.0}}

        result = combine(scored, {"params": 1.0, "follows": 1.0}, limit=2)

        assert result == ["y", "x"]

    def test_weights_change_the_order_and_missing_kinds_are_left_out(self):
        scored = {"params": {"x": 1.0}, "memory": {"y": 1.0}, "skills": {"z": 9.0}}

        result = combine(scored, {"params": 1.0, "memory": 2.0}, limit=5)

        assert result == ["y", "x"]

    def test_caps_the_added_tools_and_ignores_empty_kinds(self):
        scored = {"params": {"x": 3.0, "y": 2.0, "z": 1.0}, "follows": {}}

        assert combine(scored, {"params": 1.0, "follows": 1.0}, limit=2) == ["x", "y"]


class TestScoreTask:
    def test_counts_a_task_shown_once_additions_fill_the_gap(self):
        score = score_task(
            expected=["a", "b"],
            views=[["a"], ["c"]],
            additions=[["b"], []],
            read_only={"b": False},
        )

        assert (score.shown_before, score.shown_after) == (False, True)
        assert (score.added, score.added_expected, score.added_writes) == (1, 1, 1)
        assert score.queries == 2

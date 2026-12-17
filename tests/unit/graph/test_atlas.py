"""Unit tests for the MCP-Atlas runner and scorer."""

import pytest
from graph.atlas_score import (
    gold_skills,
    task_scores,
)
from graph.atlas_search import (
    merge_round_robin,
    personalized_pagerank,
    usage_links,
)

pytestmark = pytest.mark.unit


class TestAtlasSearch:
    """Merging, usage links and PageRank."""

    def test_round_robin_takes_each_list_in_turn_without_repeats(self):
        merged = merge_round_robin([["a", "b", "c"], ["b", "d"], ["e"]], limit=4)
        assert merged == ["a", "b", "e", "d"]

    def test_usage_links_count_same_task_both_ways_and_next_forward(self):
        links = usage_links([{"gold": ["x", "y"], "calls": ["x", "y", "y"]}])
        assert links["x"]["y"] == 2.0
        assert links["y"]["x"] == 1.0

    def test_pagerank_moves_mass_to_linked_tools(self):
        links = {"a": {"b": 1.0}, "b": {"a": 1.0}}
        rank = personalized_pagerank(links, {"a": 1.0})
        assert rank["b"] > 0
        assert rank["a"] > rank["b"]
        assert sum(rank.values()) == pytest.approx(1.0)


class TestAtlasScore:
    """The gold-skill rule and per-task measures."""

    def test_gold_skill_needs_two_shared_tools_unless_small(self):
        skills = [
            {"name": "big", "tools": ["s/a", "s/b", "s/c"]},
            {"name": "small", "tools": ["s/d"]},
        ]
        assert gold_skills(["/atlas/s/a", "/atlas/s/d"], skills) == ["small"]
        assert gold_skills(["/atlas/s/a", "/atlas/s/b"], skills) == ["big"]

    def test_full_recall_needs_every_gold_tool(self):
        scores = task_scores(["/atlas/s/a", "/atlas/t/b"], ["/atlas/s/a", "x/y"], [], [])
        assert scores["full_recall_10"] == 0.0
        assert scores["recall_10"] == 0.5
        assert scores["server_recall_5"] == 0.5
        assert scores["skill_recall_5"] is None

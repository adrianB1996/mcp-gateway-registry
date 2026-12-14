"""Unit tests for scripts/graph/load_graph.py."""

import pytest
from graph.load_graph import build_graph
from graph.snapshot import (
    Snapshot,
    SnapshotServer,
    SnapshotSkill,
    SnapshotTool,
)

from registry.graph.store import InMemoryGraphStore

pytestmark = pytest.mark.unit


def _snapshot() -> Snapshot:
    tool = SnapshotTool(id="/billing/refund", name="refund", description="Refund.", input_schema={})
    server = SnapshotServer(
        id="/billing", name="billing", title="Billing", description="", tags=[], tools=[tool]
    )
    skill = SnapshotSkill(id="/skills/refunds", name="refunds", description="", body="")
    return Snapshot(source="test", servers=[server], skills=[skill])


def _extraction() -> dict:
    return {
        "servers": {
            "/billing": {
                "system": "Stripe",
                "capabilities": ["payments"],
                "domain": "Finance",
                "scope": "main",
                "is_main_instance": True,
                "tools": [
                    {
                        "tool_name": "refund",
                        "actions": ["refund payment"],
                        "entities": ["payment"],
                        "effect": "writes",
                    }
                ],
            }
        },
        "skills": {
            "/skills/refunds": {
                "actions": ["refund payment"],
                "capabilities": ["payments"],
                "named_tools": ["Refund", "send_email"],
            }
        },
    }


class TestBuildGraph:
    """Extraction to nodes and edges."""

    def test_skill_and_tool_meet_at_the_same_action(self):
        store = InMemoryGraphStore()
        parts = build_graph(_snapshot(), _extraction())
        store.merge_nodes(parts.nodes.values())
        store.merge_edges(parts.edges.values())
        performers = store.neighbours(("Action", "refund payment"), "PERFORMS", direction="in")
        assert sorted(node.label for node, _ in performers) == ["Skill", "Tool"]

    def test_named_tool_links_by_name_and_unknown_one_dangles(self):
        parts = build_graph(_snapshot(), _extraction())
        uses = [e for (t, _, _), e in parts.edges.items() if t == "USES"]
        assert [(e.target, e.props["step"]) for e in uses] == [(("Tool", "/billing/refund"), 1)]
        assert dict(parts.dangling) == {"send_email": 1}

    def test_system_and_domain_are_normalized(self):
        parts = build_graph(_snapshot(), _extraction())
        assert ("System", "stripe") in parts.nodes
        assert ("Domain", "finance") in parts.nodes

    def test_hash_is_stable(self):
        first = build_graph(_snapshot(), _extraction()).graph_hash()
        assert first == build_graph(_snapshot(), _extraction()).graph_hash()


class TestMergeLabels:
    """Synonym merging by vector, without a model."""

    def test_close_labels_merge_to_the_most_frequent(self):
        from collections import Counter

        from graph.merge_labels import plan_merges

        counts = Counter({"refund payment": 3, "refund a payment": 1, "list invoices": 2})
        vectors = {
            "refund payment": [1.0, 0.0],
            "refund a payment": [0.99, 0.05],
            "list invoices": [0.0, 1.0],
        }
        mapping, review = plan_merges(counts, vectors)
        assert mapping == {"refund a payment": "refund payment"}
        assert review == []

    def test_borderline_pair_is_reported_not_merged(self):
        from collections import Counter

        from graph.merge_labels import plan_merges

        counts = Counter({"a": 1, "b": 1})
        mapping, review = plan_merges(counts, {"a": [1.0, 0.0], "b": [0.88, 0.475]})
        assert mapping == {}
        assert [pair[:2] for pair in review] == [("a", "b")]

    def test_apply_merges_removes_duplicates(self):
        from graph.merge_labels import apply_merges

        extraction = {
            "servers": {
                "/s": {
                    "capabilities": ["crm"],
                    "tools": [{"actions": ["x", "y"], "entities": []}],
                }
            },
            "skills": {},
        }
        merged = apply_merges(extraction, {"action": {"y": "x"}, "entity": {}, "capability": {}})
        assert merged["servers"]["/s"]["tools"][0]["actions"] == ["x"]
        assert extraction["servers"]["/s"]["tools"][0]["actions"] == ["x", "y"]

    def test_opposite_verbs_do_not_merge_with_same_verb(self):
        from collections import Counter

        from graph.merge_labels import plan_merges

        counts = Counter({"request code reviews": 1, "provide code reviews": 1})
        vectors = {"request code reviews": [1.0, 0.0], "provide code reviews": [0.99, 0.05]}
        mapping, review = plan_merges(counts, vectors, same_verb=True)
        assert mapping == {}
        assert [pair[:2] for pair in review] == [("provide code reviews", "request code reviews")]

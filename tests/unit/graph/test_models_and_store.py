"""Unit tests for registry/graph/models.py and registry/graph/store.py."""

import pytest
from pydantic import ValidationError

from registry.graph.models import (
    GraphEdge,
    GraphNode,
    ServerExtraction,
    ToolExtraction,
    normalize_label,
)
from registry.graph.store import (
    GraphStoreError,
    InMemoryGraphStore,
)

pytestmark = pytest.mark.unit


def _tool_and_server_store() -> InMemoryGraphStore:
    store = InMemoryGraphStore()
    store.merge_nodes(
        [
            GraphNode(label="Server", key="billing"),
            GraphNode(label="Tool", key="billing/refund", props={"name": "refund"}),
            GraphNode(label="Tool", key="billing/get_invoice"),
            GraphNode(label="Action", key="refund payment"),
        ]
    )
    return store


class TestExtraction:
    """The reply schema the builder checks model output against."""

    def test_labels_are_normalized(self):
        tool = ToolExtraction(
            tool_name=" refund ",
            actions=["Refund  Payment"],
            entities=["Invoice"],
            effect="writes",
        )
        assert tool.tool_name == "refund"
        assert tool.actions == ["refund payment"]
        assert tool.entities == ["invoice"]

    def test_too_many_actions_is_rejected(self):
        with pytest.raises(ValidationError):
            ToolExtraction(tool_name="t", actions=["a b"] * 5, effect="reads")

    def test_unknown_effect_is_rejected(self):
        with pytest.raises(ValidationError):
            ToolExtraction(tool_name="t", actions=["get invoice"], effect="deletes")

    def test_server_reply_parses_from_json(self):
        reply = (
            '{"system": "Stripe", "capabilities": ["Payments"], "domain": "finance",'
            ' "tools": [{"tool_name": "refund", "actions": ["refund payment"],'
            ' "effect": "writes"}]}'
        )
        server = ServerExtraction.model_validate_json(reply)
        assert server.capabilities == ["payments"]
        assert server.scope == "main"
        assert server.is_main_instance

    def test_normalize_label_collapses_spaces(self):
        assert normalize_label("  Data\tWarehouse ") == "data warehouse"


class TestInMemoryStore:
    """The dictionary-backed store behind the unit tests and small gates."""

    def test_merge_node_updates_props_without_duplicating(self):
        store = _tool_and_server_store()
        store.merge_nodes([GraphNode(label="Tool", key="billing/refund", props={"effect": "w"})])
        node = store.get_node("Tool", "billing/refund")
        assert node.props == {"name": "refund", "effect": "w"}
        assert store.counts()["node:Tool"] == 2

    def test_edges_are_found_both_ways(self):
        store = _tool_and_server_store()
        store.merge_edges(
            [
                GraphEdge(
                    type="ON", source=("Tool", "billing/refund"), target=("Server", "billing")
                ),
                GraphEdge(
                    type="ON", source=("Tool", "billing/get_invoice"), target=("Server", "billing")
                ),
            ]
        )
        tools = store.neighbours(("Server", "billing"), "ON", direction="in")
        assert [node.key for node, _ in tools] == ["billing/get_invoice", "billing/refund"]
        servers = store.neighbours(("Tool", "billing/refund"), "ON")
        assert [node.key for node, _ in servers] == ["billing"]

    def test_edge_between_wrong_labels_is_refused(self):
        store = _tool_and_server_store()
        edge = GraphEdge(type="ON", source=("Server", "billing"), target=("Tool", "billing/refund"))
        with pytest.raises(GraphStoreError, match="cannot join"):
            store.merge_edges([edge])

    def test_edge_to_missing_node_is_refused(self):
        store = _tool_and_server_store()
        edge = GraphEdge(type="ON", source=("Tool", "nowhere/x"), target=("Server", "billing"))
        with pytest.raises(GraphStoreError, match="missing node"):
            store.merge_edges([edge])

    def test_counts_add_up_on_feedback_edges(self):
        store = _tool_and_server_store()
        store.merge_nodes([GraphNode(label="UseCase", key="uc-1")])
        edge = GraphEdge(
            type="SOLVED_BY", source=("UseCase", "uc-1"), target=("Tool", "billing/refund")
        )
        store.add_to_counts(edge, {"success": 1})
        store.add_to_counts(edge, {"success": 1, "failure": 1})
        ((_, stored),) = store.neighbours(("UseCase", "uc-1"), "SOLVED_BY")
        assert stored.props == {"success": 2, "failure": 1}

    def test_bad_direction_is_refused(self):
        store = _tool_and_server_store()
        with pytest.raises(GraphStoreError, match="direction"):
            store.neighbours(("Server", "billing"), "ON", direction="both")

"""Integration tests for registry/graph/neo4j_store.py against a live Neo4j.

Start Neo4j with ``docker compose --profile graph up -d neo4j`` and export
``NEO4J_PASSWORD``; the tests are skipped otherwise. They clear the database.
"""

import os

import pytest

from registry.graph.models import (
    GraphEdge,
    GraphNode,
)
from registry.graph.store import GraphStoreError

pytestmark = pytest.mark.integration

NEO4J_URI: str = os.getenv("NEO4J_URI", "bolt://127.0.0.1:7687")
NEO4J_USER: str = os.getenv("NEO4J_USER", "neo4j")


@pytest.fixture
def store():
    password = os.getenv("NEO4J_PASSWORD")
    if not password:
        pytest.skip("NEO4J_PASSWORD not set")
    neo4j_store = pytest.importorskip("registry.graph.neo4j_store")
    graph = neo4j_store.Neo4jGraphStore(NEO4J_URI, NEO4J_USER, password)
    graph.clear()
    graph.ensure_constraints()
    graph.merge_nodes(
        [
            GraphNode(label="Server", key="billing"),
            GraphNode(label="Tool", key="billing/refund", props={"name": "refund"}),
            GraphNode(label="Tool", key="billing/get_invoice"),
            GraphNode(label="UseCase", key="uc-1"),
        ]
    )
    yield graph
    graph.clear()
    graph.close()


def test_merge_node_updates_props(store):
    store.merge_nodes([GraphNode(label="Tool", key="billing/refund", props={"effect": "w"})])
    assert store.get_node("Tool", "billing/refund").props == {"name": "refund", "effect": "w"}
    assert store.counts()["node:Tool"] == 2


def test_edges_are_found_both_ways(store):
    store.merge_edges(
        [
            GraphEdge(type="ON", source=("Tool", "billing/refund"), target=("Server", "billing")),
            GraphEdge(
                type="ON", source=("Tool", "billing/get_invoice"), target=("Server", "billing")
            ),
        ]
    )
    tools = store.neighbours(("Server", "billing"), "ON", direction="in")
    assert [node.key for node, _ in tools] == ["billing/get_invoice", "billing/refund"]
    assert tools[0][1].source == ("Tool", "billing/get_invoice")


def test_edge_to_missing_node_is_refused(store):
    edge = GraphEdge(type="ON", source=("Tool", "nowhere/x"), target=("Server", "billing"))
    with pytest.raises(GraphStoreError, match="missing node"):
        store.merge_edges([edge])


def test_counts_add_up(store):
    edge = GraphEdge(
        type="SOLVED_BY", source=("UseCase", "uc-1"), target=("Tool", "billing/refund")
    )
    store.add_to_counts(edge, {"success": 1})
    store.add_to_counts(edge, {"success": 1, "failure": 1})
    ((_, stored),) = store.neighbours(("UseCase", "uc-1"), "SOLVED_BY")
    assert stored.props == {"success": 2, "failure": 1}

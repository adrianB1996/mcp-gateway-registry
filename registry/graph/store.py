"""The store interface for graph search, and an in-memory store.

Search and feedback talk only to ``GraphStore``, so Neo4j can be swapped for a
MongoDB or embedded store if the experiment wins and upstream will not take a
new server. The in-memory store backs the unit tests and lets the gate run on
small corpora without Docker.
"""

from collections import defaultdict
from collections.abc import Iterable
from typing import Protocol

from .models import (
    GraphEdge,
    GraphNode,
)

NodeId = tuple[str, str]


class GraphStoreError(Exception):
    """Raised when the store is asked to do something the ontology forbids."""


class GraphStore(Protocol):
    """What search and feedback need from a graph store."""

    def merge_nodes(self, nodes: Iterable[GraphNode]) -> int:
        """Create or update nodes by (label, key); return how many were written."""
        ...

    def merge_edges(self, edges: Iterable[GraphEdge]) -> int:
        """Create or update edges by (type, source, target); return how many."""
        ...

    def get_node(self, label: str, key: str) -> GraphNode | None:
        """Return one node, or None."""
        ...

    def neighbours(
        self,
        node: NodeId,
        edge_type: str,
        direction: str = "out",
    ) -> list[tuple[GraphNode, GraphEdge]]:
        """Return the nodes joined to ``node`` by ``edge_type``, with each edge."""
        ...

    def add_to_counts(
        self,
        edge: GraphEdge,
        counts: dict[str, int],
    ) -> None:
        """Add to the numeric props of an edge, creating it if needed."""
        ...

    def counts(self) -> dict[str, int]:
        """Return node counts by label and edge counts by type."""
        ...

    def clear(self) -> None:
        """Delete everything. Only for tests and rebuilds."""
        ...


class InMemoryGraphStore:
    """A dictionary-backed ``GraphStore``."""

    def __init__(self) -> None:
        self._nodes: dict[NodeId, GraphNode] = {}
        self._edges: dict[tuple[str, NodeId, NodeId], GraphEdge] = {}
        self._out: dict[tuple[NodeId, str], set[NodeId]] = defaultdict(set)
        self._in: dict[tuple[NodeId, str], set[NodeId]] = defaultdict(set)

    def merge_nodes(self, nodes: Iterable[GraphNode]) -> int:
        written = 0
        for node in nodes:
            node_id = (node.label, node.key)
            existing = self._nodes.get(node_id)
            if existing is None:
                self._nodes[node_id] = node.model_copy(deep=True)
            else:
                existing.props.update(node.props)
            written += 1
        return written

    def _check_edge(self, edge: GraphEdge) -> None:
        try:
            edge.check_endpoints()
        except ValueError as e:
            raise GraphStoreError(str(e)) from e
        for end in (edge.source, edge.target):
            if end not in self._nodes:
                raise GraphStoreError(f"{edge.type} edge names a missing node {end}")

    def merge_edges(self, edges: Iterable[GraphEdge]) -> int:
        written = 0
        for edge in edges:
            self._check_edge(edge)
            edge_id = (edge.type, edge.source, edge.target)
            existing = self._edges.get(edge_id)
            if existing is None:
                self._edges[edge_id] = edge.model_copy(deep=True)
                self._out[(edge.source, edge.type)].add(edge.target)
                self._in[(edge.target, edge.type)].add(edge.source)
            else:
                existing.props.update(edge.props)
            written += 1
        return written

    def get_node(self, label: str, key: str) -> GraphNode | None:
        return self._nodes.get((label, key))

    def neighbours(
        self,
        node: NodeId,
        edge_type: str,
        direction: str = "out",
    ) -> list[tuple[GraphNode, GraphEdge]]:
        if direction not in {"out", "in"}:
            raise GraphStoreError(f"direction must be 'out' or 'in', not {direction!r}")
        index = self._out if direction == "out" else self._in
        found = []
        for other in sorted(index.get((node, edge_type), ())):
            edge_id = (edge_type, node, other) if direction == "out" else (edge_type, other, node)
            found.append((self._nodes[other], self._edges[edge_id]))
        return found

    def add_to_counts(
        self,
        edge: GraphEdge,
        counts: dict[str, int],
    ) -> None:
        edge_id = (edge.type, edge.source, edge.target)
        if edge_id not in self._edges:
            self.merge_edges([edge.model_copy(update={"props": {}})])
        props = self._edges[edge_id].props
        for name, amount in counts.items():
            current = props.get(name, 0)
            if not isinstance(current, int):
                raise GraphStoreError(f"edge prop {name!r} is not a count")
            props[name] = current + amount

    def counts(self) -> dict[str, int]:
        totals: dict[str, int] = defaultdict(int)
        for label, _ in self._nodes:
            totals[f"node:{label}"] += 1
        for edge_type, _, _ in self._edges:
            totals[f"edge:{edge_type}"] += 1
        return dict(sorted(totals.items()))

    def clear(self) -> None:
        self._nodes.clear()
        self._edges.clear()
        self._out.clear()
        self._in.clear()

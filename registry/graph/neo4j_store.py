"""A ``GraphStore`` backed by Neo4j.

Labels and relationship types cannot be Cypher parameters, so every one that
goes into a query string is checked against the ontology first; values always
go in as parameters. Install with ``uv sync --extra graph``.
"""

import logging
import re
from collections import defaultdict
from collections.abc import Iterable
from typing import get_args

from neo4j import (
    Driver,
    GraphDatabase,
)

from .models import (
    EdgeType,
    GraphEdge,
    GraphNode,
    NodeLabel,
)
from .store import (
    GraphStoreError,
    NodeId,
)

logger = logging.getLogger(__name__)

ALLOWED_LABELS: frozenset[str] = frozenset(get_args(NodeLabel))
ALLOWED_EDGE_TYPES: frozenset[str] = frozenset(get_args(EdgeType))
DEFAULT_DATABASE: str = "neo4j"
_PROP_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def _label(
    value: str,
) -> str:
    if value not in ALLOWED_LABELS:
        raise GraphStoreError(f"unknown node label {value!r}")
    return value


def _edge_type(
    value: str,
) -> str:
    if value not in ALLOWED_EDGE_TYPES:
        raise GraphStoreError(f"unknown edge type {value!r}")
    return value


def _prop_name(
    value: str,
) -> str:
    if not _PROP_NAME.match(value):
        raise GraphStoreError(f"bad property name {value!r}")
    return value


def _node_from_record(
    label: str,
    props: dict,
) -> GraphNode:
    props = dict(props)
    key = props.pop("key")
    return GraphNode(label=label, key=key, props=props)


class Neo4jGraphStore:
    """A ``GraphStore`` on a Neo4j database. Call ``close`` when done."""

    def __init__(
        self,
        uri: str,
        user: str,
        password: str,
        database: str = DEFAULT_DATABASE,
    ) -> None:
        self._driver: Driver = GraphDatabase.driver(uri, auth=(user, password))
        self._database = database

    def close(self) -> None:
        """Close the driver."""
        self._driver.close()

    def _run(
        self,
        query: str,
        **params: object,
    ) -> list[dict]:
        records, _, _ = self._driver.execute_query(
            query, parameters_=params, database_=self._database
        )
        return [record.data() for record in records]

    def ensure_constraints(self) -> None:
        """Make ``key`` unique for every label, which also indexes it."""
        for label in sorted(ALLOWED_LABELS):
            name = f"{label.lower()}_key"
            self._run(
                f"CREATE CONSTRAINT {name} IF NOT EXISTS "
                f"FOR (n:{_label(label)}) REQUIRE n.key IS UNIQUE"
            )

    def merge_nodes(self, nodes: Iterable[GraphNode]) -> int:
        by_label: dict[str, list[dict]] = defaultdict(list)
        for node in nodes:
            by_label[_label(node.label)].append({"key": node.key, "props": node.props})
        written = 0
        for label, rows in by_label.items():
            result = self._run(
                f"UNWIND $rows AS row MERGE (n:{label} {{key: row.key}}) "
                "SET n += row.props RETURN count(n) AS written",
                rows=rows,
            )
            written += result[0]["written"]
        return written

    def merge_edges(self, edges: Iterable[GraphEdge]) -> int:
        groups: dict[tuple[str, str, str], list[dict]] = defaultdict(list)
        for edge in edges:
            try:
                edge.check_endpoints()
            except ValueError as e:
                raise GraphStoreError(str(e)) from e
            group = (_edge_type(edge.type), _label(edge.source[0]), _label(edge.target[0]))
            groups[group].append({"s": edge.source[1], "t": edge.target[1], "props": edge.props})
        written = 0
        for (edge_type, source, target), rows in groups.items():
            result = self._run(
                f"UNWIND $rows AS row MATCH (a:{source} {{key: row.s}}) "
                f"MATCH (b:{target} {{key: row.t}}) MERGE (a)-[r:{edge_type}]->(b) "
                "SET r += row.props RETURN count(r) AS written",
                rows=rows,
            )
            if result[0]["written"] < len(rows):
                raise GraphStoreError(f"{edge_type} edges name a missing node")
            written += result[0]["written"]
        return written

    def get_node(self, label: str, key: str) -> GraphNode | None:
        rows = self._run(
            f"MATCH (n:{_label(label)} {{key: $key}}) RETURN properties(n) AS p", key=key
        )
        return _node_from_record(label, rows[0]["p"]) if rows else None

    def neighbours(
        self,
        node: NodeId,
        edge_type: str,
        direction: str = "out",
    ) -> list[tuple[GraphNode, GraphEdge]]:
        label, key = _label(node[0]), node[1]
        edge_type = _edge_type(edge_type)
        if direction == "out":
            pattern = f"(a:{label} {{key: $key}})-[r:{edge_type}]->(b)"
        elif direction == "in":
            pattern = f"(a:{label} {{key: $key}})<-[r:{edge_type}]-(b)"
        else:
            raise GraphStoreError(f"direction must be 'out' or 'in', not {direction!r}")
        rows = self._run(
            f"MATCH {pattern} RETURN labels(b)[0] AS l, properties(b) AS p, "
            "properties(r) AS rp ORDER BY b.key",
            key=key,
        )
        found = []
        for row in rows:
            other = _node_from_record(row["l"], row["p"])
            ends = (node, (other.label, other.key))
            source, target = ends if direction == "out" else ends[::-1]
            edge = GraphEdge(type=edge_type, source=source, target=target, props=row["rp"])
            found.append((other, edge))
        return found

    def add_to_counts(
        self,
        edge: GraphEdge,
        counts: dict[str, int],
    ) -> None:
        self.merge_edges([edge.model_copy(update={"props": {}})])
        sets = ", ".join(
            f"r.{_prop_name(name)} = coalesce(r.{name}, 0) + $c.{name}" for name in counts
        )
        self._run(
            f"MATCH (a:{_label(edge.source[0])} {{key: $s}})"
            f"-[r:{_edge_type(edge.type)}]->(b:{_label(edge.target[0])} {{key: $t}}) SET {sets}",
            s=edge.source[1],
            t=edge.target[1],
            c=counts,
        )

    def counts(self) -> dict[str, int]:
        totals: dict[str, int] = {}
        for row in self._run("MATCH (n) RETURN labels(n)[0] AS l, count(*) AS c"):
            totals[f"node:{row['l']}"] = row["c"]
        for row in self._run("MATCH ()-[r]->() RETURN type(r) AS t, count(*) AS c"):
            totals[f"edge:{row['t']}"] = row["c"]
        return dict(sorted(totals.items()))

    def clear(self) -> None:
        logger.warning("Deleting every node and edge in the graph store")
        self._run("MATCH (n) DETACH DELETE n")

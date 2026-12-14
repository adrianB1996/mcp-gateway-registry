#!/usr/bin/env python3
"""Turn a snapshot and its extraction into graph nodes and edges, and load them.

Build steps 5 to 7 of the plan, without the vector merge of synonyms (step 4),
which comes later: labels are merged only when they match after normalizing.
A tool name a skill mentions that matches no tool stays as a dangling reference
with a count, never a guessed link.

Usage:
    # Report counts and the graph hash only
    uv run python scripts/graph/load_graph.py \\
        --snapshot .scratchpad/graph/snapshot-core.json \\
        --extraction .scratchpad/graph/extraction-core-gemma4-12b.json

    # Also load into Neo4j (clears it first); NEO4J_PASSWORD from the environment
    uv run python scripts/graph/load_graph.py --snapshot ... --extraction ... --neo4j
"""

import argparse
import hashlib
import json
import logging
import os
import sys
from collections import Counter
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.merge_labels import (  # noqa: E402
    LABEL_KINDS,
    apply_merges,
    embed_labels,
    label_counts,
    plan_merges,
)
from graph.snapshot import (  # noqa: E402
    Snapshot,
    load_snapshot,
)
from registry.graph.models import (  # noqa: E402
    GraphEdge,
    GraphNode,
    normalize_label,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_NEO4J_URI: str = "bolt://127.0.0.1:7687"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
EMBED_CACHE_FILE: Path = _REPO_ROOT / ".scratchpad" / "graph" / "label-vectors.json"
REVIEW_PAIRS_SHOWN: int = 15


class GraphParts:
    """Nodes and edges collected while walking the extraction, without duplicates."""

    def __init__(self) -> None:
        self.nodes: dict[tuple[str, str], GraphNode] = {}
        self.edges: dict[tuple[str, tuple[str, str], tuple[str, str]], GraphEdge] = {}
        self.dangling: Counter[str] = Counter()

    def node(self, label: str, key: str, **props: object) -> tuple[str, str]:
        node_id = (label, key)
        if node_id not in self.nodes:
            self.nodes[node_id] = GraphNode(label=label, key=key, props=props)
        return node_id

    def edge(
        self,
        edge_type: str,
        source: tuple[str, str],
        target: tuple[str, str],
        **props: object,
    ) -> None:
        edge = GraphEdge(type=edge_type, source=source, target=target, props=props)
        edge.check_endpoints()
        self.edges.setdefault((edge_type, source, target), edge)

    def graph_hash(self) -> str:
        """SHA-256 over every node and edge in a fixed order."""
        rows = [n.model_dump(mode="json") for _, n in sorted(self.nodes.items())]
        rows += [e.model_dump(mode="json") for _, e in sorted(self.edges.items())]
        text = json.dumps(rows, sort_keys=True)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def counts(self) -> dict[str, int]:
        totals = Counter(f"node:{label}" for label, _ in self.nodes)
        totals.update(f"edge:{edge_type}" for edge_type, _, _ in self.edges)
        totals["dangling_tool_refs"] = sum(self.dangling.values())
        return dict(sorted(totals.items()))


def _add_server(
    parts: GraphParts,
    server,
    extraction: dict,
) -> None:
    server_id = parts.node(
        "Server",
        server.id,
        name=server.name,
        title=server.title,
        description=server.description,
        scope=normalize_label(extraction["scope"]),
        is_main_instance=extraction["is_main_instance"],
    )
    system_id = parts.node("System", normalize_label(extraction["system"]))
    parts.edge("INSTANCE_OF", server_id, system_id)
    parts.edge("IN_DOMAIN", system_id, parts.node("Domain", normalize_label(extraction["domain"])))
    for capability in extraction["capabilities"]:
        parts.edge("PROVIDES", system_id, parts.node("Capability", capability))
    by_name = {tool["tool_name"]: tool for tool in extraction["tools"]}
    for tool in server.tools:
        found = by_name[tool.name]
        tool_id = parts.node(
            "Tool", tool.id, name=tool.name, description=tool.description, effect=found["effect"]
        )
        parts.edge("ON", tool_id, server_id)
        entity_ids = [parts.node("Entity", entity) for entity in found["entities"]]
        for action in found["actions"]:
            action_id = parts.node("Action", action)
            parts.edge("PERFORMS", tool_id, action_id)
            for entity_id in entity_ids:
                parts.edge("ACTS_ON", action_id, entity_id)


def _add_skill(
    parts: GraphParts,
    skill,
    extraction: dict,
    tools_by_name: dict[str, list[tuple[str, str]]],
) -> None:
    skill_id = parts.node("Skill", skill.id, name=skill.name, description=skill.description)
    for action in extraction["actions"]:
        parts.edge("PERFORMS", skill_id, parts.node("Action", action))
    for capability in extraction["capabilities"]:
        parts.edge("NEEDS", skill_id, parts.node("Capability", capability))
    for step, name in enumerate(extraction["named_tools"], start=1):
        matches = tools_by_name.get(name.strip().lower(), [])
        if not matches:
            parts.dangling[name] += 1
        for tool_id in matches:
            parts.edge("USES", skill_id, tool_id, step=step)


def build_graph(
    snapshot: Snapshot,
    extraction: dict,
) -> GraphParts:
    """Return every node and edge for a snapshot and its extraction.

    Servers or skills the extraction failed on are left out and logged.
    """
    parts = GraphParts()
    for server in snapshot.servers:
        found = extraction["servers"].get(server.id)
        if found is None:
            logger.warning(f"No extraction for server {server.id}; left out")
            continue
        _add_server(parts, server, found)
    tools_by_name: dict[str, list[tuple[str, str]]] = {}
    for label, key in parts.nodes:
        if label == "Tool":
            name = str(parts.nodes[(label, key)].props["name"]).lower()
            tools_by_name.setdefault(name, []).append((label, key))
    for skill in snapshot.skills:
        found = extraction["skills"].get(skill.id)
        if found is None:
            logger.warning(f"No extraction for skill {skill.id}; left out")
            continue
        _add_skill(parts, skill, found, tools_by_name)
    return parts


def _load_neo4j(
    parts: GraphParts,
) -> dict[str, int]:
    from registry.graph.neo4j_store import Neo4jGraphStore

    password = os.getenv("NEO4J_PASSWORD")
    if not password:
        raise ValueError("Set NEO4J_PASSWORD (it is in .env) to load into Neo4j")
    store = Neo4jGraphStore(
        os.getenv("NEO4J_URI", DEFAULT_NEO4J_URI), os.getenv("NEO4J_USER", "neo4j"), password
    )
    try:
        store.clear()
        store.ensure_constraints()
        store.merge_nodes(parts.nodes.values())
        store.merge_edges(parts.edges.values())
        return store.counts()
    finally:
        store.close()


def _merge_synonyms(
    extraction: dict,
) -> tuple[dict, dict[str, object]]:
    counts = label_counts(extraction)
    base_url = os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL)
    mappings, report = {}, {}
    for kind in LABEL_KINDS:
        vectors = embed_labels(sorted(counts[kind]), EMBED_CACHE_FILE, base_url)
        mappings[kind], review = plan_merges(counts[kind], vectors, same_verb=kind == "action")
        report[kind] = {
            "labels": len(counts[kind]),
            "merged_away": len(mappings[kind]),
            "merges": dict(sorted(mappings[kind].items())[:REVIEW_PAIRS_SHOWN]),
            "review_pairs": review[:REVIEW_PAIRS_SHOWN],
        }
    return apply_merges(extraction, mappings), report


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Turn a snapshot and its extraction into a graph, and load it",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--extraction", type=Path, required=True)
    parser.add_argument("--neo4j", action="store_true", help="Clear Neo4j and load the graph")
    parser.add_argument("--merge", action="store_true", help="Merge synonym labels by vector")
    return parser.parse_args()


def main() -> int:
    """Build the graph, report it, and optionally load it into Neo4j."""
    args = _parse_args()
    snapshot, snapshot_sha = load_snapshot(args.snapshot)
    extraction = json.loads(args.extraction.read_text(encoding="utf-8"))
    if extraction["snapshot_sha256"] != snapshot_sha:
        logger.error("The extraction was built from another snapshot")
        return 2
    merge_report: dict[str, object] = {}
    if args.merge:
        extraction, merge_report = _merge_synonyms(extraction)
        logger.info(f"Label merges:\n{json.dumps(merge_report, indent=2)}")
    parts = build_graph(snapshot, extraction)
    report = {
        "synonyms_merged": args.merge,
        "snapshot_sha256": snapshot_sha,
        "model": extraction["model"],
        "prompt_version": extraction["prompt_version"],
        "graph_sha256": parts.graph_hash(),
        "counts": parts.counts(),
        "dangling_tool_refs": dict(parts.dangling.most_common(20)),
    }
    logger.info(f"Graph:\n{json.dumps(report, indent=2)}")
    if args.neo4j:
        logger.info(f"Neo4j now holds:\n{json.dumps(_load_neo4j(parts), indent=2)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

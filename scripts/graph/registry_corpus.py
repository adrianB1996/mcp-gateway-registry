#!/usr/bin/env python3
"""Turn a graph snapshot into a brain-eval corpus, so the local registry can load it.

The brain-eval harness registers a corpus's servers and serves their tools from
fake MCP servers; this writes the real registry in that format. Every server is
marked as padding so ``run_retrieval.py --remove-padding`` removes all of them
afterwards, and gets an ``atlas-`` or ``real-`` prefix so no path clashes with a
server already in the registry. A map from each registry tool id back to the
snapshot's tool id is written beside it.

Usage:
    uv run python scripts/graph/registry_corpus.py \\
        --snapshot .scratchpad/graph/snapshot-real.json \\
        --output .scratchpad/graph/atlas/corpus-real.json \\
        --id-map .scratchpad/graph/atlas/registry-ids.json
"""

import argparse
import json
import logging
import re
import sys
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

ATLAS_PREFIX: str = "/atlas/"
MAX_NAME_LENGTH: int = 60
_SLUG = re.compile(r"[^a-z0-9]+")


def registry_name(
    snapshot_id: str,
) -> str:
    """'/atlas/github' -> 'atlas-github'; '/fill/urn-x' -> 'real-urn-x'."""
    if snapshot_id.startswith(ATLAS_PREFIX):
        rest, prefix = snapshot_id[len(ATLAS_PREFIX) :], "atlas"
    else:
        rest, prefix = snapshot_id.strip("/").split("/", 1)[-1], "real"
    slug = _SLUG.sub("-", rest.lower()).strip("-")
    return f"{prefix}-{slug}"[:MAX_NAME_LENGTH].strip("-")


def _tool(
    name: str,
    tool: dict,
) -> dict:
    return {
        "id": f"{name}/{tool['name']}",
        "name": tool["name"],
        "description": tool["description"],
        "input_schema": tool.get("input_schema") or {"type": "object", "properties": {}},
        "read_only": True,
    }


def build_corpus(
    snapshot: dict,
) -> tuple[dict, dict[str, str]]:
    """Return the corpus and the map from registry tool id to snapshot tool id."""
    servers, id_map, seen = [], {}, set()
    for server in snapshot["servers"]:
        name = registry_name(server["id"])
        if name in seen:
            raise ValueError(f"Two servers map to {name}")
        seen.add(name)
        title = server.get("title") or server["name"]
        tools = [_tool(name, tool) for tool in server["tools"]]
        for tool, original in zip(tools, server["tools"], strict=True):
            id_map[tool["id"]] = original["id"]
        servers.append(
            {
                "id": f"/{name}",
                "name": name,
                "title": title,
                "description": (server["description"] or "").strip() or title,
                "tags": server.get("tags") or [],
                "domain": "real",
                "item_noun": "record",
                "padding": True,
                "reply": "text",
                "tools": tools,
            }
        )
    corpus = {
        "version": "real-registry",
        "seed": 0,
        "servers": servers,
        "skills": [],
        "tasks": [],
        "lookups": [],
        "collisions": [],
    }
    return corpus, id_map


def main() -> int:
    """Write the corpus and the id map."""
    parser = argparse.ArgumentParser(
        description="Turn a graph snapshot into a brain-eval corpus",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--id-map", type=Path, required=True)
    args = parser.parse_args()

    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    corpus, id_map = build_corpus(snapshot)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(corpus, indent=1) + "\n", encoding="utf-8")
    args.id_map.write_text(json.dumps(id_map, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    logger.info(f"Wrote {len(corpus['servers'])} servers and {len(id_map)} tools")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Build the real-data registry snapshot (step 4 of the plan).

The registry is every MCP-Atlas server, plus same-service look-alikes from
verified-mcp-tools (other GitHub, Slack or weather servers, for example), plus
random servers from verified-mcp-tools until the target tool count is reached.
The sample is fixed by a seed.

MCP-Atlas lists its tools by name only. Their descriptions come from a separate
file (``--atlas-tools``, a JSON list of {"server", "name", "description",
"input_schema"}); without it the snapshot holds only the verified-mcp-tools part,
which the builder can extract ahead, since its cache works per server.

verified-mcp-tools is CC BY 4.0 (AgenticResourceDiscovery on Hugging Face).

Usage:
    uv run python scripts/graph/real_registry.py \\
        --verified-dir .scratchpad/graph/data/verified-mcp-tools \\
        --atlas-template .scratchpad/graph/data/mcp-atlas-repo/mcp_server_template.json \\
        --output .scratchpad/graph/snapshot-real.json
"""

import argparse
import ast
import json
import logging
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.snapshot import (  # noqa: E402
    Snapshot,
    SnapshotServer,
    SnapshotTool,
    snapshot_hash,
    snapshot_json,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_TARGET_TOOLS: int = 5000
DEFAULT_SEED: int = 20261214
LOOKALIKES_PER_SERVICE: int = 3
MAX_TOOLS_PER_SERVER: int = 60
MIN_DESCRIBED_SHARE: float = 0.8
SHORT_KEY_LENGTH: int = 5
# Words in MCP-Atlas server names that say nothing about the service.
_NOISE = re.compile(r"(mcp|server|search|data|-|_)")
_SLUG = re.compile(r"[^a-z0-9]+")


def _service_key(
    atlas_name: str,
) -> str:
    """'osm-mcp-server' -> 'osm', 'google-maps' -> 'googlemaps'."""
    return _NOISE.sub("", atlas_name.lower())


def _same_service(
    service: str,
    server_name: str,
) -> bool:
    """Short keys such as 'git' must be a whole word; longer ones may be part of one."""
    if len(service) < SHORT_KEY_LENGTH:
        return service in _SLUG.split(server_name.lower())
    return service in _NOISE.sub("", server_name.lower())


def _parse_schema(
    text: object,
) -> dict:
    if isinstance(text, dict):
        return text
    if not isinstance(text, str) or not text:
        return {}
    try:
        value = ast.literal_eval(text)
    except (ValueError, SyntaxError):
        try:
            value = json.loads(text)
        except json.JSONDecodeError:
            return {}
    return value if isinstance(value, dict) else {}


def load_verified_servers(
    tools_path: Path,
) -> dict[str, dict]:
    """Group verified-mcp-tools rows into servers, one copy of each tool name."""
    servers: dict[str, dict] = {}
    seen: dict[str, set[str]] = defaultdict(set)
    with tools_path.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            if row.get("introspection_status") != "ok":
                continue
            key = row["server_identifier"]
            server = servers.setdefault(
                key, {"name": row["server_name"], "publisher": row["publisher"], "tools": []}
            )
            if row["tool_name"] in seen[key]:
                continue
            seen[key].add(row["tool_name"])
            server["tools"].append(
                {
                    "name": row["tool_name"],
                    "description": (row.get("tool_description") or "").strip(),
                    "input_schema": _parse_schema(row.get("input_schema") or ""),
                }
            )
    return servers


def _usable(
    server: dict,
) -> bool:
    tools = server["tools"]
    if not tools or len(tools) > MAX_TOOLS_PER_SERVER:
        return False
    described = sum(1 for tool in tools if tool["description"])
    return described / len(tools) >= MIN_DESCRIBED_SHARE


def _to_snapshot_server(
    key: str,
    server: dict,
    prefix: str,
) -> SnapshotServer:
    slug = _SLUG.sub("-", key.lower()).strip("-")
    server_id = f"/{prefix}/{slug}"
    tools = [
        SnapshotTool(
            id=f"{server_id}/{tool['name']}",
            name=tool["name"],
            description=tool["description"],
            input_schema=tool["input_schema"],
        )
        for tool in server["tools"]
    ]
    return SnapshotServer(
        id=server_id,
        name=server["name"],
        title=server["name"],
        description=f"MCP server published by {server['publisher']}.",
        tags=[],
        tools=tools,
    )


def _atlas_schema(
    row: dict,
) -> dict:
    required = list(row.get("requiredParams", []))
    names = required + list(row.get("optionalParams", []))
    return {"type": "object", "properties": {name: {} for name in names}, "required": required}


def atlas_snapshot_servers(
    atlas_tools: dict,
) -> list[SnapshotServer]:
    """Turn the output of atlas_tool_sources.py into snapshot servers.

    Tools whose description was not found keep an empty description: every
    search setup sees the same text, so the comparison stays fair.
    """
    by_server: dict[str, list[dict]] = defaultdict(list)
    for row in atlas_tools["found"] + atlas_tools["missing"]:
        by_server[row["server"]].append(row)
    servers = []
    for name, rows in sorted(by_server.items()):
        server_id = f"/atlas/{name}"
        tools = [
            SnapshotTool(
                id=f"{server_id}/{row['name']}",
                name=row["name"],
                description=row.get("description", ""),
                input_schema=_atlas_schema(row),
            )
            for row in sorted(rows, key=lambda row: row["name"])
        ]
        servers.append(
            SnapshotServer(
                id=server_id, name=name, title=name, description="", tags=[], tools=tools
            )
        )
    return servers


def pick_servers(
    verified: dict[str, dict],
    atlas_names: list[str],
    target_tools: int,
    atlas_tool_count: int,
    seed: int,
) -> tuple[list[str], list[str]]:
    """Return (look-alike keys, fill keys) from the verified servers."""
    usable = sorted(key for key, server in verified.items() if _usable(server))
    lookalikes: list[str] = []
    for atlas_name in atlas_names:
        service = _service_key(atlas_name)
        if len(service) < 3:
            continue
        matches = [
            key
            for key in usable
            if _same_service(service, verified[key]["name"]) and key not in lookalikes
        ]
        lookalikes.extend(matches[:LOOKALIKES_PER_SERVICE])
    total = atlas_tool_count + sum(len(verified[key]["tools"]) for key in lookalikes)
    rest = [key for key in usable if key not in set(lookalikes)]
    random.Random(seed).shuffle(rest)  # nosec B311 - reproducible sampling, not security
    fill: list[str] = []
    for key in rest:
        if total >= target_tools:
            break
        fill.append(key)
        total += len(verified[key]["tools"])
    return lookalikes, fill


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the real-data registry snapshot",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--verified-dir", type=Path, required=True)
    parser.add_argument("--atlas-template", type=Path, required=True)
    parser.add_argument("--atlas-tools", type=Path, help="MCP-Atlas tool descriptions, if any")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--target-tools", type=int, default=DEFAULT_TARGET_TOOLS)
    parser.add_argument("--atlas-tool-count", type=int, default=220)
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    return parser.parse_args()


def main() -> int:
    """Write the snapshot and log what went into it."""
    args = _parse_args()
    template = json.loads(args.atlas_template.read_text(encoding="utf-8"))
    atlas_names = sorted(template.get("mcpServers", template))
    verified = load_verified_servers(args.verified_dir / "tools.jsonl")
    lookalikes, fill = pick_servers(
        verified, atlas_names, args.target_tools, args.atlas_tool_count, args.seed
    )
    servers = [_to_snapshot_server(key, verified[key], "lookalike") for key in lookalikes]
    servers += [_to_snapshot_server(key, verified[key], "fill") for key in fill]
    source = "verified-mcp-tools part"
    if args.atlas_tools:
        atlas_servers = atlas_snapshot_servers(
            json.loads(args.atlas_tools.read_text(encoding="utf-8"))
        )
        servers = atlas_servers + servers
        source = "MCP-Atlas servers plus verified-mcp-tools look-alikes and fill"
    snapshot = Snapshot(source=source, servers=servers, skills=[])
    text = snapshot_json(snapshot)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(text, encoding="utf-8", newline="\n")
    report = {
        "verified_servers": len(verified),
        "usable": sum(1 for server in verified.values() if _usable(server)),
        "lookalike_servers": len(lookalikes),
        "lookalike_names": sorted({verified[key]["name"] for key in lookalikes})[:60],
        "fill_servers": len(fill),
        **snapshot.stats(),
        "sha256": snapshot_hash(text),
    }
    logger.info(f"Real registry, verified-mcp-tools part:\n{json.dumps(report, indent=2)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Draft skills for every server from the registry export alone (the cold-start test).

For each server with two or more tools, a local model writes up to three skills: a
common job that uses several of the server's tools, with a name, a "Use when..."
description and the tools in order. Only the snapshot is read: no tasks, steps, gold
tools, history skills or earlier runs. The design is fixed in
``eval_docs/kg-ontology-search/plan.md`` ("Cold-start links test").

Replies are cached per prompt, so a stopped run resumes where it left off.

Usage:
    uv run python scripts/graph/coldstart_skills.py \\
        --snapshot .scratchpad/graph/snapshot-real.json \\
        --output .scratchpad/graph/atlas/skills-coldstart.json
"""

import argparse
import json
import logging
import os
import sys
import time
from pathlib import Path

from pydantic import BaseModel, Field

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph.build_ontology import (  # noqa: E402
    DEFAULT_CACHE_DIR,
    DEFAULT_OLLAMA_URL,
    ExtractionError,
    OllamaClient,
    _extract,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_MODEL: str = "gemma4:12b"
MAX_SKILLS: int = 3
MIN_TOOLS: int = 2
MAX_DESCRIPTION_CHARS: int = 300
CACHE_KIND: str = "coldstart-skills-v1"

INSTRUCTIONS: str = """You write skills for one MCP server, from its tool list alone.

A skill is a common job a user would ask an assistant to do with this server, that
needs two or more of the server's tools used together, in order. Write up to 3
skills. Write fewer, or none, if the tools do not combine into real jobs.

For each skill give:
- name: a short kebab-case name for the job
- description: one or two sentences, starting "Use when", saying what the user wants
- tools: the tool names the job calls, in the order it calls them, chosen only from
  the list given

Base each skill only on what the tools and their descriptions say they do."""


class DraftSkill(BaseModel):
    """One skill the model proposes."""

    name: str
    description: str
    tools: list[str] = Field(default_factory=list)


class DraftSkills(BaseModel):
    """The model's reply for one server."""

    skills: list[DraftSkill] = Field(default_factory=list)


def _tool_line(
    tool: dict,
) -> str:
    """One line describing a tool: name, description and parameter names."""
    description = " ".join((tool.get("description") or "").split())[:MAX_DESCRIPTION_CHARS]
    params = sorted((tool.get("input_schema") or {}).get("properties", {}))
    suffix = f" (parameters: {', '.join(params)})" if params else ""
    return f"- {tool['name']}: {description}{suffix}"


def _server_prompt(
    server: dict,
) -> str:
    """The prompt for one server: its name, description, tags and tools."""
    lines = [f"Server: {server.get('title') or server['name']}"]
    if server.get("description"):
        lines.append(f"Description: {server['description']}")
    if server.get("tags"):
        lines.append(f"Tags: {', '.join(server['tags'])}")
    lines.append("Tools:")
    lines.extend(_tool_line(tool) for tool in server["tools"])
    return "\n".join(lines)


def _server_schema(
    tool_names: list[str],
) -> dict:
    """The reply schema for one server, with tool names limited to its own."""
    return {
        "type": "object",
        "properties": {
            "skills": {
                "type": "array",
                "maxItems": MAX_SKILLS,
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "description": {"type": "string"},
                        "tools": {"type": "array", "items": {"type": "string", "enum": tool_names}},
                    },
                    "required": ["name", "description", "tools"],
                },
            }
        },
        "required": ["skills"],
    }


def _keep_skills(
    server: dict,
    reply: DraftSkills,
) -> list[dict]:
    """Keep skills with at least two real tools of this server, as full tool ids."""
    ids = {tool["name"]: tool["id"] for tool in server["tools"]}
    kept = []
    for skill in reply.skills[:MAX_SKILLS]:
        tools: list[str] = []
        for name in skill.tools:
            if name in ids and ids[name] not in tools:
                tools.append(ids[name])
        if len(tools) < MIN_TOOLS:
            continue
        kept.append(
            {
                "name": f"{server['name']}:{skill.name}",
                "description": skill.description.strip(),
                "tools": tools,
                "server": server["id"],
            }
        )
    return kept


def _draft_server(
    client: OllamaClient,
    cache_dir: Path,
    server: dict,
) -> list[dict]:
    """Draft and check the skills for one server."""
    tool_names = [tool["name"] for tool in server["tools"]]
    reply, _ = _extract(
        client,
        cache_dir,
        CACHE_KIND,
        INSTRUCTIONS,
        _server_prompt(server),
        DraftSkills,
        schema=_server_schema(tool_names),
    )
    return _keep_skills(server, reply)


def _draft_all(
    client: OllamaClient,
    cache_dir: Path,
    servers: list[dict],
) -> tuple[list[dict], list[str]]:
    """Draft skills for every server with two or more tools; return skills and failures."""
    skills: list[dict] = []
    failed: list[str] = []
    eligible = [server for server in servers if len(server["tools"]) >= MIN_TOOLS]
    logger.info(f"{len(eligible)} of {len(servers)} servers have {MIN_TOOLS} or more tools")
    for index, server in enumerate(eligible, start=1):
        try:
            skills.extend(_draft_server(client, cache_dir, server))
        except ExtractionError as e:
            logger.warning(f"{server['id']}: {e}")
            failed.append(server["id"])
        if index % 25 == 0:
            logger.info(f"[{index}/{len(eligible)}] {len(skills)} skills so far")
    return skills, failed


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Draft skills from the registry export alone, for the cold-start test",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ollama-url", default=os.getenv("OLLAMA_URL", DEFAULT_OLLAMA_URL))
    parser.add_argument("--cache-dir", type=Path, default=DEFAULT_CACHE_DIR)
    parser.add_argument("--limit", type=int, default=0, help="Only the first N servers (0: all)")
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args()


def main() -> int:
    """Draft the skills and write them with the run's settings."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    started = time.time()
    snapshot = json.loads(args.snapshot.read_text(encoding="utf-8"))
    servers = snapshot["servers"][: args.limit] if args.limit else snapshot["servers"]
    client = OllamaClient(args.model, args.ollama_url)
    skills, failed = _draft_all(client, args.cache_dir, servers)
    seconds = round(time.time() - started, 1)
    output = {
        "settings": {"model": args.model, "cache_kind": CACHE_KIND, "snapshot": args.snapshot.name},
        "failed": failed,
        "seconds": seconds,
        "skills": skills,
    }
    args.output.write_text(json.dumps(output, indent=1), encoding="utf-8")
    servers_with = len({skill["server"] for skill in skills})
    logger.info(
        f"Wrote {len(skills)} skills for {servers_with} servers to {args.output} "
        f"({len(failed)} failed) in {seconds / 60:.1f} minutes"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

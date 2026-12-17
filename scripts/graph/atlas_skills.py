#!/usr/bin/env python3
"""Read the MCP-Atlas skills (SKILL.md files) into the JSON the runner and scorer use.

The skills in ``scripts/graph/atlas_skills/`` were written from the history half
of MCP-Atlas only, in the usual SKILL.md form: a name, a "Use when..."
description, the tools the skill uses (``allowed-tools``, as ``server/tool``)
and the steps.

Usage:
    uv run python scripts/graph/atlas_skills.py \\
        --output .scratchpad/graph/atlas/skills.json
"""

import argparse
import json
import logging
import sys
from pathlib import Path

import yaml

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

SKILLS_DIR: Path = Path(__file__).resolve().parent / "atlas_skills"


def read_skill(
    path: Path,
) -> dict:
    """Return name, description, body and tools from one SKILL.md."""
    text = path.read_text(encoding="utf-8")
    _, front, body = text.split("---\n", 2)
    meta = yaml.safe_load(front)
    if meta["name"] != path.parent.name:
        raise ValueError(f"{path}: name {meta['name']} does not match its folder")
    return {
        "name": meta["name"],
        "description": meta["description"],
        "body": body.strip(),
        "tools": list(meta["allowed-tools"]),
    }


def main() -> int:
    """Write every skill, sorted by name."""
    parser = argparse.ArgumentParser(
        description="Read the MCP-Atlas SKILL.md files into JSON",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--skills-dir", type=Path, default=SKILLS_DIR)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()

    skills = [read_skill(path) for path in sorted(args.skills_dir.glob("*/SKILL.md"))]
    args.output.write_text(json.dumps(skills, indent=1) + "\n", encoding="utf-8")
    logger.info(f"Wrote {len(skills)} skills to {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

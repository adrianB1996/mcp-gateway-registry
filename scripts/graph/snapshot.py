#!/usr/bin/env python3
"""Take a registry snapshot for the ontology graph builder.

The builder reads only this snapshot (the plan's leakage rule). A snapshot holds
what the registry shows: servers with their description and tags, tools with
their description and input schema, skills with their description and body. It
never holds tasks, goals, lookups or any eval-only field, and a skill's ground
truth tool list is dropped: the builder has to find the tools from the body.

The snapshot is written as canonical JSON with its SHA-256, so each run page can
record exactly which registry the graph was built from.

Usage:
    # Snapshot the committed core corpus
    uv run python scripts/graph/snapshot.py \\
        --corpus tests/fixtures/brain_eval/corpus.json \\
        --output .scratchpad/graph/snapshot-core.json

    # Print only the hash of a snapshot already written
    uv run python scripts/graph/snapshot.py --hash .scratchpad/graph/snapshot-core.json
"""

import argparse
import hashlib
import json
import logging
import sys
import time
from pathlib import Path

from pydantic import BaseModel

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

SNAPSHOT_VERSION: str = "1"


class SnapshotTool(BaseModel):
    """A tool as the registry shows it."""

    id: str
    name: str
    description: str
    input_schema: dict


class SnapshotServer(BaseModel):
    """A server as the registry shows it."""

    id: str
    name: str
    title: str
    description: str
    tags: list[str]
    tools: list[SnapshotTool]


class SnapshotSkill(BaseModel):
    """A skill as the registry shows it, without any ground truth."""

    id: str
    name: str
    description: str
    body: str


class Snapshot(BaseModel):
    """Everything the builder is allowed to read."""

    version: str = SNAPSHOT_VERSION
    source: str
    servers: list[SnapshotServer]
    skills: list[SnapshotSkill]

    def stats(self) -> dict[str, int]:
        """Return counts a reader can check at a glance."""
        return {
            "servers": len(self.servers),
            "tools": sum(len(server.tools) for server in self.servers),
            "skills": len(self.skills),
        }


def _server_from_corpus(
    server: dict,
) -> SnapshotServer:
    """Keep only the fields the registry shows for a corpus server."""
    tools = [
        SnapshotTool(
            id=tool["id"],
            name=tool["name"],
            description=tool["description"],
            input_schema=tool["input_schema"],
        )
        for tool in server["tools"]
    ]
    return SnapshotServer(
        id=server["id"],
        name=server["name"],
        title=server["title"],
        description=server["description"],
        tags=list(server["tags"]),
        tools=tools,
    )


def _skill_from_corpus(
    skill: dict,
) -> SnapshotSkill:
    """Keep a corpus skill's text and drop its ground truth tool list."""
    return SnapshotSkill(
        id=skill["id"],
        name=skill["name"],
        description=skill["description"],
        body=skill["body"],
    )


def snapshot_from_corpus(
    corpus: dict,
    source: str,
) -> Snapshot:
    """Build a snapshot from a brain-eval corpus, dropping every eval-only field.

    Args:
        corpus: The corpus as loaded from its JSON file.
        source: A label for the run page, such as the corpus file name.

    Returns:
        The snapshot, with servers and skills sorted by id.

    Raises:
        KeyError: If the corpus lacks a field the registry would show.
    """
    servers = sorted(
        (_server_from_corpus(server) for server in corpus["servers"]),
        key=lambda server: server.id,
    )
    skills = sorted(
        (_skill_from_corpus(skill) for skill in corpus["skills"]),
        key=lambda skill: skill.id,
    )
    return Snapshot(source=source, servers=servers, skills=skills)


def snapshot_json(
    snapshot: Snapshot,
) -> str:
    """Serialize a snapshot the same way every time, so its hash is stable."""
    return json.dumps(snapshot.model_dump(mode="json"), indent=1, sort_keys=True) + "\n"


def snapshot_hash(
    text: str,
) -> str:
    """Return the SHA-256 of a serialized snapshot."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def load_snapshot(
    path: Path,
) -> tuple[Snapshot, str]:
    """Load a snapshot file and return it with the SHA-256 of its bytes."""
    text = path.read_text(encoding="utf-8")
    return Snapshot.model_validate_json(text), snapshot_hash(text)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Take a registry snapshot for the ontology graph builder",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--corpus", type=Path, help="A brain-eval corpus JSON file")
    parser.add_argument("--output", type=Path, help="Where to write the snapshot")
    parser.add_argument("--hash", type=Path, help="Print the hash of an existing snapshot")
    return parser.parse_args()


def _write_from_corpus(
    corpus_path: Path,
    output_path: Path,
) -> None:
    start_time = time.time()
    corpus = json.loads(corpus_path.read_text(encoding="utf-8"))
    snapshot = snapshot_from_corpus(corpus, source=corpus_path.name)
    text = snapshot_json(snapshot)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(text, encoding="utf-8", newline="\n")
    logger.info(f"Snapshot counts:\n{json.dumps(snapshot.stats(), indent=2)}")
    logger.info(f"Wrote {output_path} sha256={snapshot_hash(text)}")
    logger.info(f"Completed in {time.time() - start_time:.1f} seconds")


def main() -> int:
    """Write a snapshot from a corpus, or print an existing snapshot's hash."""
    args = _parse_args()
    if args.hash:
        _, digest = load_snapshot(args.hash)
        print(digest)
        return 0
    if not (args.corpus and args.output):
        logger.error("Give --corpus and --output, or --hash")
        return 2
    _write_from_corpus(args.corpus, args.output)
    return 0


if __name__ == "__main__":
    sys.exit(main())

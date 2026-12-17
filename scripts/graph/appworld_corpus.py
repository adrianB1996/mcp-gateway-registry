#!/usr/bin/env python3
"""Add AppWorld's apps to the real-server corpus, as servers named ``aw-<app>``.

The result is the corpus the AppWorld runs register and the graph is built
from: the 525 real MCP servers of the MCP-Atlas runs plus one server per
AppWorld app (``api_docs`` left out, since finding APIs is the search's job).
Each app's tools are its APIs, with AppWorld's own descriptions and parameter
schemas; an app's description is the one AppWorld's ``api_docs`` app gives.

AppWorld's data may be redistributed only in encrypted form, so the output
belongs in the git-ignored scratchpad.

Usage:
    uv run python scripts/graph/appworld_corpus.py \\
        --real .scratchpad/graph/atlas/corpus-real.json \\
        --docs .scratchpad/appworld/root/data/api_docs \\
        --app-descriptions .scratchpad/appworld/app-descriptions.json \\
        --output .scratchpad/appworld/corpus-real-appworld.json
"""

import argparse
import hashlib
import json
import logging
import sys
from pathlib import Path
from typing import Any

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

SERVER_PREFIX: str = "aw-"
SKIPPED_APPS: frozenset[str] = frozenset({"api_docs"})


def app_servers(
    docs_dir: Path,
    descriptions: dict[str, str],
) -> list[dict[str, Any]]:
    """One corpus server per AppWorld app."""
    servers = []
    for doc_file in sorted((docs_dir / "standard").glob("*.json")):
        app = doc_file.stem
        if app in SKIPPED_APPS:
            continue
        routes = json.loads(doc_file.read_text(encoding="utf-8"))
        calls = json.loads((docs_dir / "function_calling" / doc_file.name).read_text("utf-8"))
        name = f"{SERVER_PREFIX}{app}"
        tools = []
        for call in calls:
            function = call["function"]
            api = function["name"].split("__", 1)[1]
            tools.append(
                {
                    "id": f"/{name}/{api}",
                    "name": api,
                    "description": function.get("description", ""),
                    "input_schema": function.get("parameters")
                    or {"type": "object", "properties": {}},
                    "read_only": routes[api]["method"].upper() == "GET",
                }
            )
        servers.append(
            {
                "id": f"/{name}",
                "name": name,
                "title": app.replace("_", " ").title(),
                "description": descriptions.get(app, app),
                "tags": [],
                "domain": "appworld",
                "item_noun": "record",
                "padding": False,
                "reply": "text",
                "tools": tools,
            }
        )
    return servers


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Add AppWorld's apps to the real-server corpus",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--real", type=Path, required=True)
    parser.add_argument("--docs", type=Path, required=True)
    parser.add_argument("--app-descriptions", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    """Write the merged corpus and log its size and hash."""
    args = _parse_args()
    corpus = json.loads(args.real.read_text(encoding="utf-8"))
    listed = json.loads(args.app_descriptions.read_text(encoding="utf-8"))
    descriptions = {item["name"]: item["description"] for item in listed}
    added = app_servers(args.docs, descriptions)
    taken = {server["name"] for server in corpus["servers"]}
    clashes = [server["name"] for server in added if server["name"] in taken]
    if clashes:
        raise ValueError(f"AppWorld server names already in the corpus: {clashes}")
    corpus["servers"] = corpus["servers"] + added
    text = json.dumps(corpus, indent=1)
    args.output.write_text(text, encoding="utf-8")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    logger.info(
        f"Wrote {args.output}: {len(corpus['servers'])} servers "
        f"({len(added)} AppWorld apps, {sum(len(s['tools']) for s in added)} APIs), sha256 {digest}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

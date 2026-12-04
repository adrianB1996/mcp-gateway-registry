#!/usr/bin/env python3
"""Score rules for giving tool calls to searches, on a real run's audit timeline.

Reads one caller's MCP audit records for the time a task run took, labels each
record with the task it came from (tasks ran one at a time, in report order),
and scores the rules in ``attribution.py``. It can add a pause between tasks,
because the eval starts each task seconds after the last while real users
pause between tasks, and the rules that link searches depend on that pause.

Example usage:
    export MONGODB_CONNECTION_STRING='mongodb://user:password@localhost:27017/?directConnection=true'
    uv run python scripts/brain_eval/attribution_check.py \\
        evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json \\
        --since 2026-12-04T07:44:00 --until 2026-12-04T10:17:30 --output attribution.json
"""

import argparse
import json
import logging
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pymongo import MongoClient

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from brain_eval.attribution import (  # noqa: E402
    SEARCH_TOOLS,
    Event,
    attribute_chain,
    attribute_next_search,
    attribute_window,
    label_events,
    score_rule,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_DATABASE: str = "mcp_registry"
DEFAULT_COLLECTION: str = "audit_events_default"
DEFAULT_CALLER: str = "service-account-admin-bot"
# The gateway's own MCP server, which serves search_registry and get_skill_content.
GATEWAY_SERVER: str = "airegistry-tools"
SKILL_TOOL: str = "get_skill_content"
PAUSES_SECONDS: tuple[int, ...] = (0, 30, 45)
# (gap before a search, most searches, idle limit or None) for each chain rule tried.
CHAIN_RULES: tuple[tuple[int, int, int | None], ...] = (
    (8, 5, None),
    (15, 3, None),
    (15, 5, None),
    (30, 5, None),
    (8, 5, 30),
    (15, 3, 30),
    (15, 5, 30),
    (15, 5, 45),
)
WINDOWS_SECONDS: tuple[int, ...] = (60, 300)


def _event(
    doc: dict[str, Any],
) -> Event:
    server = doc["mcp_server"]["name"]
    tool = doc["mcp_request"]["tool_name"]
    if server == GATEWAY_SERVER:
        kind = "search" if tool in SEARCH_TOOLS else "skill" if tool == SKILL_TOOL else "other"
        return Event(time=doc["timestamp"], kind=kind, tool=tool)
    return Event(time=doc["timestamp"], kind="call", tool=f"{server}/{tool}")


def _read_events(
    args: argparse.Namespace,
) -> list[Event]:
    uri = os.environ.get("MONGODB_CONNECTION_STRING")
    if not uri:
        raise ValueError("Set MONGODB_CONNECTION_STRING to the registry's MongoDB or DocumentDB")
    query = {
        "log_type": "mcp_server_access",
        "identity.username": args.caller,
        "mcp_request.method": "tools/call",
        "timestamp": {"$gte": args.since, "$lte": args.until},
    }
    projection = {"timestamp": 1, "mcp_server.name": 1, "mcp_request.tool_name": 1}
    with MongoClient(uri) as client:
        docs = client[args.database][args.collection].find(query, projection).sort("timestamp", 1)
        events = [_event(doc) for doc in docs]
    logger.info(f"Read {len(events)} tool calls by {args.caller} between the two times")
    return events


def _with_pause(
    events: list[Event],
    pause_seconds: float,
) -> list[Event]:
    """Shift each task's events so that tasks are ``pause_seconds`` further apart."""
    shifted, offset, previous = [], 0.0, None
    for event in events:
        if previous is not None and event.task != previous:
            offset += pause_seconds
        previous = event.task
        shifted.append(event.model_copy(update={"time": event.time + timedelta(seconds=offset)}))
    return shifted


def _rules(
    events: list[Event],
) -> dict[str, dict[int, list[int]]]:
    rules = {"next_search": attribute_next_search(events)}
    for gap, limit, idle in CHAIN_RULES:
        name = f"chain {gap}s x{limit}" + (f" idle {idle}s" if idle else "")
        rules[name] = attribute_chain(events, gap, limit, idle)
    for window in WINDOWS_SECONDS:
        rules[f"window {window}s"] = attribute_window(events, window)
    return rules


def _score_all(
    events: list[Event],
    tasks: list[dict],
) -> dict[str, Any]:
    slices = {}
    for split in ("tuning", "hidden"):
        slices[split] = {t["task_id"] for t in tasks if t["split"] == split}
        slices[f"{split}, multi-step"] = {
            t["task_id"] for t in tasks if t["split"] == split and len(t["expected_tools"]) > 1
        }
    results: dict[str, Any] = {}
    for pause in PAUSES_SECONDS:
        paused = _with_pause(events, pause)
        for name, owned in _rules(paused).items():
            key = f"pause {pause}s, {name}"
            results[key] = {
                label: score_rule(paused, owned, ids).model_dump() for label, ids in slices.items()
            }
    return results


def _print(
    results: dict[str, Any],
) -> None:
    for label in ("tuning", "tuning, multi-step", "hidden", "hidden, multi-step"):
        print(f"\n{label}")
        print(f"  {'rule':40} {'recall':>7} {'leakage':>8} {'complete':>9} {'call leakage':>13}")
        for key, slices in results.items():
            row = slices[label]
            print(
                f"  {key:40} {row['recall']:7.3f} {row['leakage']:8.3f} "
                f"{row['complete_tasks']:4}/{row['tasks']:<4} {row['call_leakage']:13.3f}"
            )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Example usage:")[1],
    )
    parser.add_argument("report", help="tasks.json of the run the timeline comes from")
    parser.add_argument("--since", type=datetime.fromisoformat, required=True, help="UTC start")
    parser.add_argument("--until", type=datetime.fromisoformat, required=True, help="UTC end")
    parser.add_argument("--caller", default=DEFAULT_CALLER, help="identity.username of the run")
    parser.add_argument("--database", default=DEFAULT_DATABASE)
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--output", required=True, help="Where to write the scores as JSON")
    parser.add_argument("--debug", action="store_true", help="Log at DEBUG level")
    return parser.parse_args()


def main() -> int:
    """Read the timeline, label it, score every rule and write the results."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    tasks = json.loads(Path(args.report).read_text(encoding="utf-8"))["tasks"]
    events, missing = label_events(_read_events(args), tasks)
    logger.info(f"Labelled the timeline; {missing} reported calls were not in it")
    results = _score_all(events, tasks)
    output = {"report": args.report, "caller": args.caller, "missing_calls": missing, **results}
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    _print(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())

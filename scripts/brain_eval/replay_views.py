#!/usr/bin/env python3
"""Replay the agent's searches and test whether graph links would show the missing tools.

Three steps, each its own subcommand, so the slow ones run once:

1. ``views``: send every search query from a task report to the running
   registry and record what the gateway's ``search_registry`` would show for it:
   ``tools[]`` plus every server's ``matching_tools``, ranked by relevance.
2. ``entities``: ask a local model, once per tool, which business entities the
   tool reads or changes, from the metadata a registry holds (server name and
   description, tool name, description and parameters).
3. ``score``: widen each view with each kind of link in ``graph_links.py`` and
   report, per slice, how often every expected tool appears and what the
   additions cost. No agent runs; this measures what search could show, not
   whether the agent would use it.

Example usage:
    # 1. Views, against a registry in arm B's state
    uv run python scripts/brain_eval/replay_views.py views \\
        evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json \\
        --output views.json

    # 2. Entities, with the local model
    uv run python scripts/brain_eval/replay_views.py entities --output entities.json

    # 3. Score
    uv run python scripts/brain_eval/replay_views.py score \\
        evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json \\
        --views views.json --entities entities.json --output scores.json
"""

import argparse
import json
import logging
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import httpx

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from brain_eval import build_corpus  # noqa: E402
from brain_eval.auth import TokenSource, load_client_credentials  # noqa: E402
from brain_eval.corpus import Corpus  # noqa: E402
from brain_eval.fake_servers import load_corpus  # noqa: E402
from brain_eval.graph_links import (  # noqa: E402
    LINK_KINDS,
    ToolInfo,
    build_links,
    expand,
    expand_by_goal,
    score_task,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

REPO_ROOT: Path = _SCRIPTS_DIR.parent
DEFAULT_REGISTRY_URL: str = "http://localhost"
DEFAULT_CREDENTIALS: Path = REPO_ROOT / ".oauth-tokens" / "admin-bot.json"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
DEFAULT_MODEL: str = "nemotron-3.5-lightning:30b"
# The gateway's search_registry default; the eval agent seldom changes it.
MAX_RESULTS: int = 10
SEARCH_TIMEOUT_SECONDS: float = 30.0
MODEL_TIMEOUT_SECONDS: float = 120.0
MAX_ENTITIES: int = 6
LIMITS: tuple[int, ...] = (3, 5, 10)
ENTITY_PROMPT: str = (
    "You build a knowledge graph of business tools. From the tool below, list the "
    "business entities it reads or changes, as short lowercase singular noun phrases "
    "such as 'invoice', 'bank account' or 'accounting period'. Name entities, not "
    "actions. At most {max_entities}. Reply with JSON only: "
    '{{"entities": ["..."]}}\n\n'
    "Server: {server_title}. {server_description}\n"
    "Tool: {tool_name}. {tool_description}\n"
    "Parameters: {params}"
)


def _tool_infos(
    corpus: Corpus,
) -> list[ToolInfo]:
    """Describe every tool on the core servers the way the registry holds it."""
    infos = []
    for server in corpus.servers:
        if server.padding:
            continue
        for tool in server.tools:
            infos.append(
                ToolInfo(
                    id=f"{server.name}/{tool.name}",
                    server=server.name,
                    text=f"{tool.name} {tool.description}",
                    params=sorted(tool.input_schema.get("properties", {})),
                    read_only=tool.read_only,
                )
            )
    return infos


def _rank_view(
    data: dict[str, Any],
) -> list[str]:
    """Rank tools[] and servers' matching_tools as the gateway's search_registry does."""
    rows: dict[str, float] = {}
    for tool in data.get("tools", []):
        key = f"{tool.get('server_path', '').strip('/')}/{tool.get('tool_name', '')}"
        rows.setdefault(key, tool.get("relevance_score") or 0.0)
    for server in data.get("servers", []):
        for match in server.get("matching_tools") or []:
            key = f"{server.get('path', '').strip('/')}/{match.get('tool_name', '')}"
            rows.setdefault(key, match.get("relevance_score") or 0.0)
    ranked = sorted(rows, key=lambda key: rows[key], reverse=True)
    return ranked[:MAX_RESULTS]


def _collect_views(
    args: argparse.Namespace,
) -> None:
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    source = TokenSource(load_client_credentials(Path(args.client_credentials)))
    cache: dict[str, list[str]] = {}
    tasks = {}
    with httpx.Client(timeout=SEARCH_TIMEOUT_SECONDS) as client:
        for task in report["tasks"]:
            views = []
            for query in task["searches"]:
                if query not in cache:
                    response = client.post(
                        f"{args.registry_url}/api/search/semantic",
                        headers={"Authorization": f"Bearer {source.token(min_seconds=30)}"},
                        json={"query": query, "max_results": MAX_RESULTS},
                    )
                    response.raise_for_status()
                    cache[query] = _rank_view(response.json())
                views.append(cache[query])
            tasks[task["task_id"]] = {"queries": task["searches"], "views": views}
    output = {"report": str(args.report), "max_results": MAX_RESULTS, "tasks": tasks}
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    logger.info(f"Replayed {len(cache)} distinct queries for {len(tasks)} tasks into {args.output}")


def _ask_entities(
    client: httpx.Client,
    args: argparse.Namespace,
    prompt: str,
) -> list[str]:
    body = {
        "model": args.model,
        "messages": [{"role": "user", "content": prompt}],
        "format": "json",
        "stream": False,
        "think": False,
        "options": {"temperature": 0.0, "seed": 0},
    }
    response = client.post(f"{args.ollama_url}/api/chat", json=body)
    response.raise_for_status()
    content = response.json()["message"]["content"]
    try:
        entities = json.loads(content).get("entities", [])
    except json.JSONDecodeError:
        logger.warning(f"The model's reply was not JSON: {content[:200]}")
        return []
    return [str(entity) for entity in entities][:MAX_ENTITIES]


def _extract_entities(
    args: argparse.Namespace,
) -> None:
    corpus = load_corpus(Path(args.corpus))
    start = time.time()
    entities: dict[str, list[str]] = {}
    with httpx.Client(timeout=MODEL_TIMEOUT_SECONDS) as client:
        for server in corpus.servers:
            if server.padding:
                continue
            for tool in server.tools:
                prompt = ENTITY_PROMPT.format(
                    max_entities=MAX_ENTITIES,
                    server_title=server.title,
                    server_description=server.description,
                    tool_name=tool.name,
                    tool_description=tool.description,
                    params=", ".join(sorted(tool.input_schema.get("properties", {}))) or "none",
                )
                tool_id = f"{server.name}/{tool.name}"
                entities[tool_id] = _ask_entities(client, args, prompt)
                logger.debug(f"{tool_id}: {entities[tool_id]}")
    output = {"model": args.model, "prompt": ENTITY_PROMPT, "entities": entities}
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    logger.info(f"Extracted entities for {len(entities)} tools in {time.time() - start:.1f} s")


def _remembered_tools(
    report: dict[str, Any],
) -> dict[str, list[str]]:
    """Tools invoked in tuning runs of each goal that ended without hitting a limit.

    A stand-in for Phase 2's memory with perfect goal matching: it uses only what
    the gateway could observe (calls after a search), never the expected tools.
    """
    counts: dict[str, Counter] = defaultdict(Counter)
    for task in report["tasks"]:
        if task["split"] == "tuning" and not task.get("error"):
            counts[task["goal_id"]].update(set(task["invocations"]))
    return {
        goal: [tool for tool, _ in sorted(counter.items(), key=lambda item: (-item[1], item[0]))]
        for goal, counter in counts.items()
    }


def _slices(
    task: dict[str, Any],
) -> list[str]:
    names = ["all", f"split {task['split']}", f"{len(task['expected_tools'])} expected tools"]
    if task["split"] == "hidden":
        seen = task["goal_seen_in_tuning"]
        names.append("hidden, seen goal" if seen else "hidden, unseen goal")
        if seen and len(task["expected_tools"]) > 1:
            names.append("hidden, seen goal, multi-step")
    return names


def _additions(
    kind: str,
    limit: int,
    task: dict[str, Any],
    views: list[list[str]],
    links: dict[str, dict[str, dict[str, float]]],
    memory: dict[str, list[str]],
) -> list[list[str]]:
    if kind != "use":
        return [expand(view, links[kind], limit) for view in views]
    if task["split"] != "hidden" or not task["goal_seen_in_tuning"]:
        return [[] for _ in views]
    remembered = memory.get(task["goal_id"], [])
    return [expand_by_goal(view, remembered, limit) for view in views]


def _score_all(
    report: dict[str, Any],
    views: dict[str, Any],
    links: dict[str, dict[str, dict[str, float]]],
    read_only: dict[str, bool],
) -> dict[str, Any]:
    memory = _remembered_tools(report)
    table: dict[str, dict[str, dict[str, float]]] = {}
    for kind in LINK_KINDS:
        for limit in LIMITS:
            sums: dict[str, Counter] = defaultdict(Counter)
            for task in report["tasks"]:
                task_views = views["tasks"][task["task_id"]]["views"]
                extra = _additions(kind, limit, task, task_views, links, memory)
                score = score_task(task["expected_tools"], task_views, extra, read_only)
                for name in _slices(task):
                    sums[name].update(
                        tasks=1,
                        before=score.shown_before,
                        after=score.shown_after,
                        added=score.added,
                        added_expected=score.added_expected,
                        added_writes=score.added_writes,
                        queries=score.queries,
                    )
            table[f"{kind} +{limit}"] = {name: dict(counter) for name, counter in sums.items()}
    return table


def _print_table(
    table: dict[str, Any],
    slices: list[str],
) -> None:
    for name in slices:
        print(f"\n{name}")
        print(
            f"  {'links':14} {'tasks':>5} {'before':>7} {'after':>7} {'added/query':>12} "
            f"{'writes/query':>13} {'expected added':>15}"
        )
        for label, sums in table.items():
            row = sums.get(name)
            if not row:
                continue
            tasks, queries = row["tasks"], max(row.get("queries", 0), 1)
            print(
                f"  {label:14} {tasks:5} {row.get('before', 0) / tasks:7.3f} "
                f"{row.get('after', 0) / tasks:7.3f} {row.get('added', 0) / queries:12.1f} "
                f"{row.get('added_writes', 0) / queries:13.2f} {row.get('added_expected', 0):15}"
            )


def _score(
    args: argparse.Namespace,
) -> None:
    corpus = load_corpus(Path(args.corpus))
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    views = json.loads(Path(args.views).read_text(encoding="utf-8"))
    entities = json.loads(Path(args.entities).read_text(encoding="utf-8"))["entities"]
    tools = _tool_infos(corpus)
    skill_tools = [skill.tools for skill in corpus.skills]
    links = {
        kind: build_links(kind, tools, skill_tools=skill_tools, entities=entities)
        for kind in LINK_KINDS
        if kind != "use"
    }
    for kind, kind_links in links.items():
        logger.info(f"{kind}: {sum(len(n) for n in kind_links.values()) // 2} links")
    read_only = {tool.id: tool.read_only for tool in tools}
    table = _score_all(report, views, links, read_only)
    Path(args.output).write_text(json.dumps(table, indent=2), encoding="utf-8")
    slices = [
        "all",
        "split tuning",
        "split hidden",
        "hidden, seen goal",
        "hidden, seen goal, multi-step",
        "hidden, unseen goal",
        "1 expected tools",
        "2 expected tools",
        "3 expected tools",
    ]
    _print_table(table, slices)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n\n")[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Example usage:")[1],
    )
    parser.add_argument("--debug", action="store_true", help="Log at DEBUG level")
    parser.add_argument("--corpus", default=str(build_corpus.CORPUS_FILE), help="Corpus file")
    commands = parser.add_subparsers(dest="command", required=True)

    views = commands.add_parser("views", help="Replay a report's searches against the registry")
    views.add_argument("report", help="tasks.json from run_tasks.py")
    views.add_argument("--registry-url", default=DEFAULT_REGISTRY_URL)
    views.add_argument("--client-credentials", default=str(DEFAULT_CREDENTIALS))
    views.add_argument("--output", required=True)

    entities = commands.add_parser("entities", help="Extract entities per tool with a local model")
    entities.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    entities.add_argument("--model", default=DEFAULT_MODEL)
    entities.add_argument("--output", required=True)

    score = commands.add_parser("score", help="Widen the views with each kind of link")
    score.add_argument("report", help="The tasks.json the views came from")
    score.add_argument("--views", required=True)
    score.add_argument("--entities", required=True)
    score.add_argument("--output", required=True)
    return parser.parse_args()


def main() -> int:
    """Run one subcommand."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    handlers = {"views": _collect_views, "entities": _extract_entities, "score": _score}
    handlers[args.command](args)
    return 0


if __name__ == "__main__":
    sys.exit(main())

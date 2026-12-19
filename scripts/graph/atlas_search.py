#!/usr/bin/env python3
"""Run MCP-Atlas requests through graph search or the registry's tool-level search.

Each task is searched twice: once with the whole request as one query, and once
per step (from ``split_steps.py``), with the steps' top 10 lists merged
round-robin. The design is fixed in ``eval_docs/kg-ontology-search/plan.md``
("The MCP-Atlas test, fixed before scoring"); ``atlas_score.py`` scores the output.

Usage:
    # Graph search
    uv run python scripts/graph/atlas_search.py graph --split test \\
        --output .scratchpad/graph/atlas/run-graph.json
    # Tool-level search, against the local registry with the real registry loaded
    uv run python scripts/graph/atlas_search.py registry --split test \\
        --output .scratchpad/graph/atlas/run-tool-level.json
"""

import argparse
import json
import logging
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import graph.graph_search as graph_search  # noqa: E402
from graph.graph_search import GraphSearch  # noqa: E402
from graph.load_graph import _merge_synonyms  # noqa: E402
from graph.run_gate import (  # noqa: E402
    DEFAULT_MINILM_PATH,
    MINILM_CACHE_FILE,
    _minilm_embedder,
)
from graph.snapshot import load_snapshot  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

ATLAS_DIR: Path = _REPO_ROOT / ".scratchpad" / "graph" / "atlas"
PER_STEP: int = 10
SEEDS: int = 10
RESTART: float = 0.15
ITERATIONS: int = 30
WEIGHT_USAGE: float = 0.5
ATLAS_TOOL_PREFIX: str = "/atlas/"
# The registry rejects longer queries; both searches get the same cut.
MAX_QUERY_CHARS: int = 512


def merge_round_robin(
    lists: list[list[str]],
    limit: int = PER_STEP,
) -> list[str]:
    """Take the first of each list, then the second, and so on, without repeats."""
    merged: list[str] = []
    for rank in range(max((len(ranked) for ranked in lists), default=0)):
        for ranked in lists:
            if rank < len(ranked) and ranked[rank] not in merged:
                merged.append(ranked[rank])
    return merged[:limit]


def load_skills(
    path: Path,
) -> list[dict]:
    """Load skills with full tool ids.

    The history skills are a list naming MCP-Atlas tools as ``server/tool``; drafted
    skills (``coldstart_skills.py``) are a dict whose ``skills`` already hold full ids.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, dict):
        return data["skills"]
    for skill in data:
        skill["tools"] = [ATLAS_TOOL_PREFIX + tool for tool in skill["tools"]]
    return data


def usage_links(
    tasks: list[dict],
) -> dict[str, dict[str, float]]:
    """Weighted links from history: same task (both ways) and called next (forward)."""
    links: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
    for task in tasks:
        tools = task["gold"]
        for a in tools:
            for b in tools:
                if a != b:
                    links[a][b] += 1.0
        for a, b in zip(task["calls"], task["calls"][1:], strict=False):
            if a != b:
                links[a][b] += 1.0
    return {a: dict(out) for a, out in links.items()}


def personalized_pagerank(
    links: dict[str, dict[str, float]],
    seeds: dict[str, float],
) -> dict[str, float]:
    """Personalized PageRank over the usage links, restarting at the seeds."""
    total = sum(seeds.values())
    if total <= 0:
        return {}
    restart = {tool: weight / total for tool, weight in seeds.items()}
    rank = dict(restart)
    for _ in range(ITERATIONS):
        nxt: dict[str, float] = defaultdict(float)
        dangling = 0.0
        for tool, mass in rank.items():
            out = links.get(tool)
            if not out:
                dangling += mass
                continue
            weight_sum = sum(out.values())
            for target, weight in out.items():
                nxt[target] += (1 - RESTART) * mass * weight / weight_sum
        for tool, share in restart.items():
            nxt[tool] += (RESTART + (1 - RESTART) * dangling) * share
        rank = dict(nxt)
    return rank


class GraphRunner:
    """Graph search per step: text and server context, skills, usage links."""

    def __init__(
        self,
        search: GraphSearch,
        skills: list[dict],
        links: dict[str, dict[str, float]],
        embed: Callable[[list[str]], dict[str, list[float]]],
        use_skills: bool,
        use_usage: bool,
    ) -> None:
        self._search = search
        self._skills = skills
        self._links = links
        self._embed = embed
        self._use_skills = use_skills
        self._use_usage = use_usage
        texts = [f"{skill['name']}: {skill['description']}" for skill in skills]
        self._skill_vectors = embed(texts)
        self._skill_texts = texts
        # Tools the memory recalled for the current task: extra PageRank seeds.
        self.memory_seeds: list[str] = []

    def _skill_scores(self, query: str) -> dict[str, float]:
        query_vector = self._embed([query])[query]
        scores = {}
        for skill, text in zip(self._skills, self._skill_texts, strict=True):
            vector = self._skill_vectors[text]
            scores[skill["name"]] = sum(a * b for a, b in zip(query_vector, vector, strict=True))
        return scores

    def rank(self, query: str) -> tuple[list[str], list[str]]:
        """Return the top tools and the ranked skill names for one query."""
        scores = self._search.score_tools(query)
        skill_scores = self._skill_scores(query)
        if self._use_skills:
            for skill in self._skills:
                for tool in skill["tools"]:
                    if tool in scores:
                        scores[tool] += max(0.0, skill_scores[skill["name"]])
        if self._use_usage:
            top = sorted(scores, key=lambda t: -scores[t])[:SEEDS]
            seeds = {t: max(scores[t], 0.0) for t in top}
            best = max(seeds.values(), default=0.0)
            for tool in self.memory_seeds:
                seeds[tool] = max(seeds.get(tool, 0.0), best)
            ppr = personalized_pagerank(self._links, seeds)
            peak = max(ppr.values(), default=0.0)
            if peak > 0:
                for tool, mass in ppr.items():
                    if tool in scores:
                        scores[tool] += WEIGHT_USAGE * mass / peak
        tools = sorted(scores, key=lambda t: -scores[t])[:PER_STEP]
        skills = sorted(skill_scores, key=lambda s: -skill_scores[s])
        return tools, skills


class RegistryRunner:
    """The registry's tool-level search, mapped back to snapshot tool ids."""

    def __init__(self, client: object, id_map: dict[str, str]) -> None:
        self._client = client
        self._id_map = id_map
        self.memory_seeds: list[str] = []

    def rank(self, query: str) -> tuple[list[str], list[str]]:
        """Return the top tools for one query; skills are not loaded in the registry."""
        response = self._client.semantic_search(
            query, entity_types=["mcp_server", "tool"], max_results=PER_STEP
        )
        tools = []
        for result in response.tools:
            key = f"{result.server_path.strip('/')}/{result.tool_name}"
            tools.append(self._id_map.get(key, f"unmapped:{key}"))
        return tools, []


def _run_tasks(
    runner: GraphRunner | RegistryRunner,
    tasks: list[dict],
    steps: dict[str, list[str]],
    memory: dict[str, list[str]],
) -> dict[str, dict]:
    results = {}
    for index, task in enumerate(tasks, start=1):
        runner.memory_seeds = memory.get(task["id"], [])
        whole_tools, whole_skills = runner.rank(task["prompt"][:MAX_QUERY_CHARS])
        step_tools, step_skills = [], []
        for step in steps[task["id"]]:
            tools, skills = runner.rank(step)
            step_tools.append(tools)
            step_skills.append(skills[:PER_STEP])
        results[task["id"]] = {
            "whole": whole_tools,
            "whole_skills": whole_skills[:PER_STEP],
            "steps": merge_round_robin(step_tools),
            "step_skills": merge_round_robin(step_skills),
        }
        if index % 25 == 0:
            logger.info(f"[{index}/{len(tasks)}]")
    return results


def _graph_runner(
    args: argparse.Namespace,
    history: list[dict],
    queries: list[str],
) -> GraphRunner:
    graph_search.WEIGHT_ACTION = 1.0 if args.actions else 0.0
    snapshot, snapshot_sha = load_snapshot(args.snapshot)
    extraction = json.loads(args.extraction.read_text(encoding="utf-8"))
    if extraction["snapshot_sha256"] != snapshot_sha:
        raise ValueError("The extraction was built from another snapshot")
    extraction, _ = _merge_synonyms(extraction)
    embed = _minilm_embedder(DEFAULT_MINILM_PATH, MINILM_CACHE_FILE)
    # One batch for every query, so the cache file is written once, not per query.
    embed(sorted(set(queries)))
    skills = load_skills(args.skills)
    if args.link_skills:
        # Cold start: links come from drafted skills, not from history tasks.
        link_tasks = [
            {"gold": skill["tools"], "calls": skill["tools"]}
            for skill in load_skills(args.link_skills)
        ]
        links = usage_links(link_tasks)
    else:
        links = usage_links(history)
    search = GraphSearch(snapshot, extraction, embed)
    return GraphRunner(search, skills, links, embed, not args.no_skills, not args.no_usage)


def _registry_runner(args: argparse.Namespace) -> RegistryRunner:
    from brain_eval.run_retrieval import _client

    client_args = argparse.Namespace(
        registry_url=args.registry_url, client_credentials=args.client_credentials, token_file=None
    )
    id_map = json.loads(args.id_map.read_text(encoding="utf-8"))
    return RegistryRunner(_client(client_args), id_map)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run MCP-Atlas requests through a search",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("side", choices=["graph", "registry"])
    parser.add_argument("--split", default="test", choices=["test", "history"])
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tasks", type=Path, default=ATLAS_DIR / "tasks.json")
    parser.add_argument("--steps", type=Path, default=ATLAS_DIR / "steps.json")
    parser.add_argument("--skills", type=Path, default=ATLAS_DIR / "skills.json")
    parser.add_argument(
        "--snapshot", type=Path, default=_REPO_ROOT / ".scratchpad/graph/snapshot-real.json"
    )
    parser.add_argument(
        "--extraction",
        type=Path,
        default=_REPO_ROOT / ".scratchpad/graph/extraction-real-gemma4-12b-v4.json",
    )
    parser.add_argument("--no-usage", action="store_true", help="Variant: no usage links")
    parser.add_argument("--no-skills", action="store_true", help="Variant: no skill boost")
    parser.add_argument("--actions", action="store_true", help="Variant: per-tool actions on")
    parser.add_argument(
        "--link-skills",
        type=Path,
        help="Build the links from this skills file instead of the history tasks (cold start)",
    )
    parser.add_argument(
        "--memory-seeds",
        type=Path,
        help="Variant: a memory run (atlas_memory.py) whose remembered tools seed the PageRank",
    )
    parser.add_argument("--registry-url", default="http://localhost")
    parser.add_argument(
        "--client-credentials",
        type=Path,
        default=_REPO_ROOT.parent / "brain-eval" / ".oauth-tokens" / "admin-bot.json",
    )
    parser.add_argument("--id-map", type=Path, default=ATLAS_DIR / "registry-ids.json")
    return parser.parse_args()


def main() -> int:
    """Search every task of one split and write the ranked lists."""
    args = _parse_args()
    start = time.time()
    all_tasks = json.loads(args.tasks.read_text(encoding="utf-8"))["tasks"]
    tasks = [task for task in all_tasks if task["split"] == args.split]
    history = [task for task in all_tasks if task["split"] == "history"]
    steps = json.loads(args.steps.read_text(encoding="utf-8"))
    queries = [task["prompt"][:MAX_QUERY_CHARS] for task in tasks]
    queries += [step for task in tasks for step in steps[task["id"]]]
    if args.side == "graph":
        runner = _graph_runner(args, history, queries)
    else:
        runner = _registry_runner(args)
    memory = {}
    if args.memory_seeds:
        memory_run = json.loads(args.memory_seeds.read_text(encoding="utf-8"))
        memory = {tid: r["remembered"] for tid, r in memory_run["results"].items()}
    results = _run_tasks(runner, tasks, steps, memory)
    settings = {
        "side": args.side,
        "split": args.split,
        "usage": not args.no_usage,
        "skills": not args.no_skills,
        "actions": args.actions,
        "skills_file": args.skills.name,
        "links_from": args.link_skills.name if args.link_skills else "history",
        "memory_seeds": args.memory_seeds.name if args.memory_seeds else None,
    }
    output = {"settings": settings, "results": results}
    args.output.write_text(json.dumps(output, indent=1) + "\n", encoding="utf-8")
    logger.info(f"Wrote {len(results)} tasks to {args.output} in {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

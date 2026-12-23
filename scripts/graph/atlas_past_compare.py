#!/usr/bin/env python3
"""Repeat the ToolRet comparison on MCP-Atlas, with the settings chosen on ToolRet.

Only the benchmark's own tools are searched. ``jobs`` writes the past jobs that
``past_skills.py`` turns into skills. ``final`` scores the test tasks.

Example usage:
    uv run python scripts/graph/atlas_past_compare.py final \\
        --settings .scratchpad/toolret/settings.json --output .scratchpad/atlas-past \\
        --model .scratchpad/graph/models/all-MiniLM-L6-v2 --registry ../pr1-rebase
"""

import argparse
import json
import logging
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.atlas_search import (  # noqa: E402
    ATLAS_DIR,
    ATLAS_TOOL_PREFIX,
    MAX_QUERY_CHARS,
    merge_round_robin,
)
from graph.toolret_ceiling import ToolSearch  # noqa: E402
from graph.toolret_compare import (  # noqa: E402
    MINIMUMS,
    Learner,
    PastWork,
    _groups,
    arrange,
    check_links,
    messy,
    read_skills,
)
from graph.toolret_data import Question, embed  # noqa: E402

logger = logging.getLogger(__name__)

MAX_REQUESTS: int = 5


def _tools() -> dict[str, dict]:
    """Return the benchmark's own tools by id, each with its server."""
    snapshot = json.loads((ATLAS_DIR.parent / "snapshot-real.json").read_text(encoding="utf-8"))
    tools = {}
    for server in snapshot["servers"]:
        if not server["id"].startswith(ATLAS_TOOL_PREFIX):
            continue
        info = {
            "path": server["id"],
            "server_name": server["name"],
            "description": server["description"],
            "tags": server["tags"],
        }
        for tool in server["tools"]:
            tools[f"{server['id']}/{tool['name']}"] = {
                "name": tool["name"],
                "description": tool["description"],
                "inputSchema": tool["input_schema"],
                "server": info,
            }
    return tools


def _jobs(
    history: list[dict],
    tools: dict[str, dict],
) -> list[dict]:
    """Return one past job per set of two or more tools used by a history task."""
    requests: dict[tuple[str, ...], list[str]] = {}
    for task in history:
        used = tuple(dict.fromkeys(task["calls"]))
        key = next((known for known in requests if set(known) == set(used)), used)
        requests.setdefault(key, []).append(task["prompt"])
    return [
        {
            "id": f"atlas-job-{number}",
            "tool_ids": list(used),
            "requests": texts[:MAX_REQUESTS],
            "tools": [
                {
                    "name": tools[tool]["name"],
                    "description": tools[tool]["description"],
                    "parameters": list(tools[tool]["inputSchema"].get("properties", {})),
                }
                for tool in used
            ],
        }
        for number, (used, texts) in enumerate(requests.items())
        if len(used) > 1
    ]


def _final(
    tasks: list[dict],
    tools: dict[str, dict],
    jobs: list[dict],
    args: argparse.Namespace,
) -> list[dict]:
    """Search every test task once with every method."""
    cache = args.output / "vectors"
    cache.mkdir(exist_ok=True)
    search = ToolSearch(tools, args.model, cache / "tools")
    history = [task for task in tasks if task["split"] == "history"]
    test = [task for task in tasks if task["split"] == "test"]
    past_texts = [task["prompt"][:MAX_QUERY_CHARS] for task in history]
    written = json.loads((args.output / "skills.json").read_text(encoding="utf-8"))
    skill_texts = [f"{skill['name']}: {skill['description']}" for skill in written]
    skill_vectors = embed(skill_texts, args.model, cache / "skills")
    names = [tools[tool_id]["name"] for tool_id in search.ids]
    skills = read_skills(written, skill_vectors, names, search.ids, search.vectors)
    check_links(skills, {job["id"]: job for job in jobs})
    clean = PastWork(
        past_texts,
        embed(past_texts, args.model, cache / "history"),
        [list(dict.fromkeys(task["calls"])) for task in history],
        skills,
        skill_vectors,
    )
    levels = {
        "all history": Learner(clean),
        "messy": Learner(messy(clean, search.ids, search.vectors)),
    }
    settings = json.loads(args.settings.read_text(encoding="utf-8"))
    minimums = {name: (settings[name]["parts"][0][1],) for name in MINIMUMS}
    steps = json.loads((ATLAS_DIR / "steps.json").read_text(encoding="utf-8"))
    texts = [task["prompt"][:MAX_QUERY_CHARS] for task in test]
    vectors = embed(texts, args.model, cache / "test")
    results = []
    for task, text, vector in zip(test, texts, vectors, strict=True):
        question = Question(task["id"], text, frozenset(task["gold"]))
        found = search.top(text, vector)
        result = {"id": task["id"], "needed": sorted(question.tools)} | _groups(question, jobs)
        for level, learner in levels.items():
            lists = learner.lists(text, vector, found, minimums)
            result[level] = arrange(found, lists, settings)
        parts = steps[task["id"]]
        part_vectors = embed(parts, args.model, cache / "parts")
        split = [search.top(p, v) for p, v in zip(parts, part_vectors, strict=True)]
        result["all history"]["request splitting"] = merge_round_robin(split)
        results.append(result)
    return results


def main() -> None:
    """Write the past jobs, or run the test tasks."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("jobs", "final"))
    parser.add_argument("--output", type=Path, required=True, help="Folder for this check")
    parser.add_argument("--settings", type=Path, help="Settings chosen on ToolRet")
    parser.add_argument("--model", type=Path, help="Folder of the embedding model")
    parser.add_argument("--registry", type=Path, help="Improved search checkout")
    args = parser.parse_args()
    tools = _tools()
    tasks = json.loads((ATLAS_DIR / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    jobs = _jobs([task for task in tasks if task["split"] == "history"], tools)
    args.output.mkdir(exist_ok=True)
    if args.stage == "jobs":
        (args.output / "jobs.json").write_text(json.dumps(jobs) + "\n", encoding="utf-8")
        logger.info(f"{len(tools)} tools, {len(jobs)} past jobs")
        return
    if not (args.settings and args.model and args.registry):
        parser.error("final needs --settings, --model and --registry")
    sys.path.insert(0, str(args.registry.resolve()))
    results = _final(tasks, tools, jobs, args)
    (args.output / "final.json").write_text(json.dumps(results) + "\n", encoding="utf-8")
    logger.info(f"Wrote {len(results)} test tasks")


if __name__ == "__main__":
    main()

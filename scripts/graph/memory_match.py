#!/usr/bin/env python3
"""Test a memory cut-off that follows the best match, in the live search reply's layout.

The design is fixed in ``eval_docs/kg-ontology-search/memory-match-plan.md``. ``draw`` picks
the unused ToolRet questions, ``run`` searches everything once, and ``score`` reports it.

Example usage:
    uv run python scripts/graph/memory_match.py draw --output .scratchpad/memory-match
    uv run python scripts/graph/split_steps.py --tasks .scratchpad/memory-match/tasks.json \\
        --output .scratchpad/memory-match/steps.json
    uv run python scripts/graph/memory_match.py run --output .scratchpad/memory-match
    uv run python scripts/graph/memory_match.py score --output .scratchpad/memory-match
"""

import argparse
import json
import logging
import random
import sys
import time
from collections import defaultdict
from pathlib import Path

import numpy as np

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.atlas_memory import user_of  # noqa: E402
from graph.atlas_past_compare import _tools  # noqa: E402
from graph.atlas_score import _bootstrap, _sign_flip  # noqa: E402
from graph.atlas_search import (  # noqa: E402
    ATLAS_DIR,
    MAX_QUERY_CHARS,
    merge_round_robin,
)
from graph.past_work import Memory  # noqa: E402
from graph.past_work_score import _score, _verdict  # noqa: E402
from graph.toolret_ceiling import ToolSearch  # noqa: E402
from graph.toolret_compare import (  # noqa: E402
    JOBS,
    SAME_JOB,
    PastWork,
    messy,
)
from graph.toolret_data import (  # noqa: E402
    NEAR_REPEAT,
    Question,
    embed,
    far_from_test,
    load_questions,
    load_tools,
    load_training,
)

logger = logging.getLogger(__name__)

SEED: int = 20261224
DRAWN: int = 1000
USERS: int = 10
TOOLS_SHOWN: int = 6
MEMORY_SHOWN: int = 8
LIVE: float = 0.3
STRICT: float = 0.6
SHARE_OF_BEST: float = 0.7
FLOOR: float = 0.2
CHARS_PER_TOKEN: int = 4

SEARCH: str = "search alone"
LIVE_RULE: str = "memory, live rule"
STRICT_RULE: str = "memory, strict rule"
NEW_RULE: str = "memory, new rule"
NEW_CUT: str = "memory, new rule cut to the live rule's length"
SPLIT: str = "request splitting"
SPLIT_NEW: str = "request splitting, memory by the new rule"
GROUPS: tuple[str, ...] = ("ToolRet repeated", "ToolRet new", "ToolRet one tool", "MCP-Atlas")
PLANNED: tuple[tuple[str, str], ...] = (
    (NEW_RULE, LIVE_RULE),
    (NEW_RULE, STRICT_RULE),
    (SPLIT_NEW, NEW_RULE),
)

Answer = dict[str, dict[str, list[str]]]


def recall(
    memory: Memory,
    text: str,
    vector: np.ndarray,
) -> dict[str, list[str]]:
    """Return the tools each memory rule lists for one request."""
    scores = memory.scores(text, vector)
    cut = max(FLOOR, SHARE_OF_BEST * float(scores.max()))
    return {
        name: memory.tools(scores, low, MEMORY_SHOWN)
        for name, low in ((LIVE_RULE, LIVE), (STRICT_RULE, STRICT), (NEW_RULE, cut))
    }


def answer(
    found: list[str],
    split: list[str],
    recalled: dict[str, list[str]],
) -> Answer:
    """Return every method's reply: tools from search, and the tools memory lists."""
    found, split = found[:TOOLS_SHOWN], split[:TOOLS_SHOWN]
    new = recalled[NEW_RULE]
    parts = {name: (found, listed) for name, listed in recalled.items()}
    parts[SEARCH] = (found, [])
    parts[NEW_CUT] = (found, new[: len(recalled[LIVE_RULE])])
    parts[SPLIT] = (split, [])
    parts[SPLIT_NEW] = (split, new)
    return {name: {"search": top, "memory": listed} for name, (top, listed) in parts.items()}


def _near_any(
    vectors: np.ndarray,
    others: np.ndarray,
) -> np.ndarray:
    return (vectors @ others.T).max(axis=1) >= NEAR_REPEAT


def _draw_repeated(
    jobs: list[dict],
    rows: dict[str, int],
    vectors: np.ndarray,
    rng: random.Random,
) -> list[str]:
    """Take one past question out of each of 1,000 jobs, skipping near copies of others."""
    past = [key for job in jobs for key in job["question_ids"]]
    past_vectors = vectors[[rows[key] for key in past]]
    drawn = []
    for job in rng.sample(jobs, len(jobs)):
        key = rng.choice(job["question_ids"])
        close = past_vectors @ vectors[rows[key]] >= NEAR_REPEAT
        # The question itself is always one of the matches.
        if close.sum() == 1:
            drawn.append(key)
        if len(drawn) == DRAWN:
            break
    return drawn


def _draw_unseen(
    training: list[Question],
    vectors: np.ndarray,
    allowed: np.ndarray,
    jobs: list[dict],
    rng: random.Random,
) -> dict[str, list[str]]:
    """Draw 1,000 new jobs and 1,000 one-tool questions from outside the past work."""
    past = {key for job in jobs for key in job["question_ids"]}
    past_vectors = vectors[[row for row, q in enumerate(training) if q.id in past]]
    by_tool: dict[str, list[set[str]]] = defaultdict(list)
    for job in jobs:
        for tool in job["tool_ids"]:
            by_tool[tool].append(set(job["tool_ids"]))
    drawn: dict[str, list[str]] = {"ToolRet new": [], "ToolRet one tool": []}
    for row in rng.sample(range(len(training)), len(training)):
        question = training[row]
        group = drawn["ToolRet new" if len(question.tools) > 1 else "ToolRet one tool"]
        if len(group) == DRAWN or question.id in past or not allowed[row]:
            continue
        near = [tools for tool in question.tools for tools in by_tool[tool]]
        repeats = any(len(question.tools & t) >= SAME_JOB * len(question.tools) for t in near)
        if len(question.tools) > 1 and repeats:
            continue
        if not _near_any(vectors[[row]], past_vectors)[0]:
            group.append(question.id)
        if all(len(group) == DRAWN for group in drawn.values()):
            break
    return drawn


def _load_toolret(
    args: argparse.Namespace,
) -> dict:
    """Load ToolRet's tools, its training questions with vectors, and the past jobs."""
    cache = args.data / "vectors"
    tools, published = load_tools(args.data)
    training = load_training(args.data, published)
    return {
        "tools": tools,
        "training": training,
        "vectors": embed([q.text for q in training], args.model, cache / "training"),
        "rows": {q.id: row for row, q in enumerate(training)},
        "jobs": json.loads((args.data / "jobs.json").read_text(encoding="utf-8"))[:JOBS],
    }


def _draw(
    args: argparse.Namespace,
) -> None:
    """Pick the unused questions and write them for the scorer and the splitter."""
    data = _load_toolret(args)
    questions = load_questions(args.data)
    question_vectors = embed(
        [q.text for q in questions], args.model, args.data / "vectors" / "questions"
    )
    allowed = far_from_test(data["training"], data["vectors"], questions, question_vectors)
    rng = random.Random(SEED)  # nosec B311 - reproducible sampling, not cryptography
    groups = {
        "ToolRet repeated": _draw_repeated(data["jobs"], data["rows"], data["vectors"], rng)
    } | _draw_unseen(data["training"], data["vectors"], allowed, data["jobs"], rng)
    args.output.mkdir(exist_ok=True)
    (args.output / "groups.json").write_text(json.dumps(groups) + "\n", encoding="utf-8")
    tasks = [
        {"id": key, "prompt": data["training"][data["rows"][key]].text}
        for keys in groups.values()
        for key in keys
    ]
    (args.output / "tasks.json").write_text(json.dumps({"tasks": tasks}) + "\n", encoding="utf-8")
    logger.info(f"Drew { ({name: len(keys) for name, keys in groups.items()}) }")


def _split_results(
    search: ToolSearch,
    steps: dict[str, list[str]],
    model: Path,
    cache: Path,
) -> dict[str, list[str]]:
    """Search each part of each request and take the results in turn."""
    parts = sorted({part[:MAX_QUERY_CHARS] for listed in steps.values() for part in listed})
    vectors = dict(zip(parts, embed(parts, model, cache), strict=True))
    found = {part: search.top(part, vectors[part]) for part in parts}
    return {
        key: merge_round_robin([found[part[:MAX_QUERY_CHARS]] for part in listed])
        for key, listed in steps.items()
    }


def _memories(
    past: PastWork,
    search: ToolSearch,
) -> dict[str, Memory]:
    """Teach one memory from the past work and one from the messy past work."""
    wrong = messy(past, search.ids, search.vectors)
    return {
        "clean": Memory(past.texts, past.vectors, past.used),
        "messy": Memory(wrong.texts, wrong.vectors, wrong.used),
    }


def _run_toolret(
    args: argparse.Namespace,
) -> list[dict]:
    """Search the 3,000 drawn questions once."""
    data = _load_toolret(args)
    groups = json.loads((args.output / "groups.json").read_text(encoding="utf-8"))
    steps = json.loads((args.output / "steps.json").read_text(encoding="utf-8"))
    held_out = {key for keys in groups.values() for key in keys}
    past = [key for job in data["jobs"] for key in job["question_ids"] if key not in held_out]
    items = [data["training"][data["rows"][key]] for key in past]
    search = ToolSearch(data["tools"], args.model, args.data / "vectors" / "tools")
    vectors = data["vectors"][[data["rows"][key] for key in past]]
    used = [sorted(q.tools) for q in items]
    memories = _memories(PastWork([q.text for q in items], vectors, used, [], vectors), search)
    logger.info(f"{len(past)} past questions")
    split = _split_results(search, steps, args.model, args.output / "vectors" / "parts")
    results = []
    for group, keys in groups.items():
        for key in keys:
            row = data["rows"][key]
            question, vector = data["training"][row], data["vectors"][row]
            found = search.top(question.text, vector)
            result = {"id": key, "group": group, "needed": sorted(question.tools)}
            for level, memory in memories.items():
                recalled = recall(memory, question.text, vector)
                result[level] = answer(found, split[key], recalled)
            results.append(result)
    return results


def _run_atlas(
    args: argparse.Namespace,
) -> list[dict]:
    """Search MCP-Atlas with its halves swapped, with shared, messy and personal memory."""
    tools = _tools()
    cache = args.output / "vectors"
    search = ToolSearch(tools, args.model, cache / "atlas-tools")
    tasks = json.loads((ATLAS_DIR / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    past = [task for task in tasks if task["split"] == "test"]
    test = [task for task in tasks if task["split"] == "history"]
    past_texts = [task["prompt"][:MAX_QUERY_CHARS] for task in past]
    past_vectors = embed(past_texts, args.model, cache / "atlas-past")
    used = [list(dict.fromkeys(task["calls"])) for task in past]
    memories = _memories(PastWork(past_texts, past_vectors, used, [], past_vectors), search)
    own: dict[str, Memory] = {}
    for user in {user_of(task["id"], USERS) for task in test}:
        rows = [row for row, task in enumerate(past) if user_of(task["id"], USERS) == user]
        own[user] = Memory(
            [past_texts[r] for r in rows], past_vectors[rows], [used[r] for r in rows]
        )
    all_steps = json.loads((ATLAS_DIR / "steps.json").read_text(encoding="utf-8"))
    steps = {task["id"]: all_steps[task["id"]] for task in test}
    split = _split_results(search, steps, args.model, cache / "atlas-parts")
    texts = [task["prompt"][:MAX_QUERY_CHARS] for task in test]
    results = []
    for task, text, vector in zip(
        test, texts, embed(texts, args.model, cache / "atlas-test"), strict=True
    ):
        found = search.top(text, vector)
        result = {"id": task["id"], "group": "MCP-Atlas", "needed": sorted(set(task["gold"]))}
        levels = memories | {"personal": own[user_of(task["id"], USERS)]}
        for level, memory in levels.items():
            result[level] = answer(found, split[task["id"]], recall(memory, text, vector))
        results.append(result)
    return results


def _shown(
    results: list[dict],
    level: str,
) -> list[dict]:
    """Return the results with each reply as one list of the tools it shows."""
    return [
        {
            "needed": r["needed"],
            level: {m: list(dict.fromkeys(a["search"] + a["memory"])) for m, a in r[level].items()},
        }
        for r in results
        if level in r
    ]


def compare(
    groups: dict[str, list[dict]],
    level: str,
    pairs: tuple[tuple[str, str], ...],
) -> list[dict]:
    """Compare each pair of methods in each group, with Holm correction over all of them."""
    tests = []
    for method, against in pairs:
        for group, results in groups.items():
            measure = "share" if group == "MCP-Atlas" else "full"
            shown = _shown(results, level)
            gains = [
                _score(r, level, method, measure) - _score(r, level, against, measure)
                for r in shown
            ]
            rng = random.Random(SEED)  # nosec B311 - reproducible resampling, not cryptography
            test = {"method": method, "against": against, "group": group}
            test |= {"gain": float(np.mean(gains)), "interval": _bootstrap(gains, rng)}
            tests.append(test | {"p": _sign_flip(gains, rng)})
    running = 0.0
    for place, test in enumerate(sorted(tests, key=lambda t: t["p"])):
        running = max(running, min(1.0, test["p"] * (len(tests) - place)))
        test["holm"] = running
        test["verdict"] = _verdict(test)
    return tests


def _tokens(
    reply: dict[str, list[str]],
    tools: dict[str, dict],
) -> float:
    """Estimate a reply's size: search tools in full, memory's tools by name."""
    full = sum(len(json.dumps(tools[t] | {"server": None})) for t in reply["search"])
    names = sum(len(tools[t]["name"]) + len(t.rsplit("/", 1)[0]) for t in reply["memory"])
    return (full + names) / CHARS_PER_TOKEN


def _report(
    groups: dict[str, list[dict]],
    level: str,
    tools: dict[str, dict],
) -> None:
    """Log each method's score, tools shown and reply size in each group."""
    logger.info(f"\n{level}: score, tools shown, tokens | " + " | ".join(groups))
    for method in next(iter(groups.values()))[0][level]:
        cells = []
        for group, results in groups.items():
            measure = "share" if group == "MCP-Atlas" else "full"
            shown = _shown(results, level)
            score = np.mean([_score(r, level, method, measure) for r in shown])
            count = np.mean([len(r[level][method]) for r in shown])
            size = np.mean([_tokens(r[level][method], tools) for r in results])
            cells.append(f"{score:.1%}, {count:.1f}, {size:.0f}")
        logger.info(f"  {method} | " + " | ".join(cells))


def _log_tests(
    title: str,
    tests: list[dict],
) -> None:
    logger.info(f"\n{title}")
    for t in tests:
        low, high = t["interval"]
        logger.info(
            f"  {t['group']}: {t['method']} against {t['against']}: {t['gain'] * 100:+.1f} "
            f"({low * 100:+.1f} to {high * 100:+.1f}), p {t['holm']:.4f}: {t['verdict']}"
        )


def _score_all(
    args: argparse.Namespace,
) -> None:
    """Report the planned comparisons, then the figures with no claim."""
    results = json.loads((args.output / "results.json").read_text(encoding="utf-8"))
    groups = {name: [r for r in results if r["group"] == name] for name in GROUPS}
    tools = load_tools(args.data)[0] | _tools()
    for level in ("clean", "messy"):
        _report(groups, level, tools)
    atlas = {"MCP-Atlas": groups["MCP-Atlas"]}
    _report(atlas, "personal", tools)
    _log_tests("Planned comparisons", compare(groups, "clean", PLANNED))
    rule = ((NEW_RULE, LIVE_RULE),)
    _log_tests("Same list length", compare(groups, "clean", ((NEW_CUT, LIVE_RULE),)))
    _log_tests("Messy past work", compare(groups, "messy", rule))
    _log_tests("Personal memory", compare(atlas, "personal", rule))
    alone = tuple((name, SEARCH) for name in (LIVE_RULE, NEW_RULE, SPLIT, SPLIT_NEW))
    _log_tests("Against search alone", compare(groups, "clean", alone))


def main() -> None:
    """Draw the questions, run the searches or score them."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("draw", "run", "score"))
    parser.add_argument("--output", type=Path, required=True, help="Folder for this test")
    parser.add_argument("--data", type=Path, default=Path(".scratchpad/toolret"))
    parser.add_argument(
        "--model", type=Path, default=Path(".scratchpad/graph/models/all-MiniLM-L6-v2")
    )
    parser.add_argument("--registry", type=Path, default=Path("../pr1-rebase"))
    args = parser.parse_args()
    sys.path.insert(0, str(args.registry.resolve()))
    started = time.time()
    if args.stage == "draw":
        _draw(args)
    elif args.stage == "run":
        results = _run_atlas(args) + _run_toolret(args)
        (args.output / "results.json").write_text(json.dumps(results) + "\n", encoding="utf-8")
    else:
        _score_all(args)
    logger.info(f"Done in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()

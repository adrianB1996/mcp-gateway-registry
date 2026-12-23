#!/usr/bin/env python3
"""Compare memory, skills, used-together counts and a skills graph on ToolRet.

The design is fixed in ``eval_docs/kg-ontology-search/toolret-plan.md``. ``settings`` chooses
each method's settings on the practice questions. ``final`` scores the final questions once.

Example usage:
    uv run python scripts/graph/toolret_compare.py settings --data .scratchpad/toolret \\
        --model .scratchpad/graph/models/all-MiniLM-L6-v2 --registry ../pr1-rebase
"""

import argparse
import json
import logging
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from itertools import combinations, product
from pathlib import Path

import numpy as np

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.atlas_search import merge_round_robin  # noqa: E402
from graph.past_work import (  # noqa: E402
    Memory,
    SkillShelf,
    partners,
    place,
    swap_some_tools,
    used_together,
)
from graph.toolret_ceiling import ToolSearch, _source  # noqa: E402
from graph.toolret_data import (  # noqa: E402
    Question,
    embed,
    load_questions,
    load_tools,
    load_training,
)

logger = logging.getLogger(__name__)

SOURCES: frozenset[str] = frozenset({"toolbench", "apigen", "toolACE"})
JOBS: int = 5000
FEWER_JOBS: int = 1500
SEED: int = 20261223
PLACES: tuple[int, ...] = (3, 5, 8)
SHARED_PLACES: tuple[int, ...] = (3, 5)
MATCHES: tuple[float, ...] = (0.3, 0.4, 0.5, 0.6, 0.7)
COUNTS: tuple[int, ...] = (1, 2, 3, 5, 10)
LIVE_PLACES: int = 8
LIVE_MATCH: float = 0.3
SAME_JOB: float = 0.8
MINIMUMS: dict[str, tuple[float, ...]] = {
    "memory": MATCHES,
    "skills list": MATCHES,
    "used-together counts": COUNTS,
    "skills graph": MATCHES,
}


@dataclass
class PastWork:
    """What every learning method may learn from."""

    texts: list[str]
    vectors: np.ndarray
    used: list[list[str]]
    skills: list[dict]
    skill_vectors: np.ndarray


@dataclass
class Learner:
    """The four methods, taught from the same past work."""

    past: PastWork
    seconds: dict[str, float] = field(default_factory=lambda: defaultdict(float))

    def __post_init__(self) -> None:
        self.memory = self._timed(
            "set up memory", Memory, self.past.texts, self.past.vectors, self.past.used
        )
        self.shelf = self._timed(
            "set up skills graph", SkillShelf, self.past.skills, self.past.skill_vectors
        )
        self.counts = self._timed("set up counts", used_together, self.past.used)

    def _timed(
        self,
        name: str,
        work: Callable,
        *args: object,
    ) -> object:
        started = time.perf_counter()
        result = work(*args)
        self.seconds[name] += time.perf_counter() - started
        return result

    def lists(
        self,
        text: str,
        vector: np.ndarray,
        found: list[str],
        minimums: dict[str, tuple[float, ...]],
    ) -> dict[tuple[str, float], list[str]]:
        """Return each method's tools for one question, at each minimum match asked for."""
        out: dict[tuple[str, float], list[str]] = {}
        scores = self._timed("memory", self.memory.scores, text, vector)
        for low in minimums["memory"]:
            out["memory", low] = self._timed("memory", self.memory.tools, scores, low)
        out["live memory", LIVE_MATCH] = self.memory.tools(scores, LIVE_MATCH, LIVE_PLACES)
        for low in minimums["skills list"]:
            near = self._timed("skills list", self.shelf.nearest, vector, low)
            out["skills list", low] = self._timed("skills list", self.shelf.tools, near)
        for low in minimums["used-together counts"]:
            out["used-together counts", low] = self._timed(
                "used-together counts", partners, found, self.counts, low
            )
        for low in minimums["skills graph"]:
            near = self._timed("skills graph", self.shelf.nearest, vector, low)
            out["skills graph", low] = self._timed("skills graph", self.shelf.walk, found, near)
        return out


def read_skills(
    written: list[dict],
    skill_vectors: np.ndarray,
    names: list[str],
    ids: list[str],
    tool_vectors: np.ndarray,
) -> list[dict]:
    """Turn the tool names read from each skill into tool ids.

    A name shared by several tools goes to the one closest in meaning to the skill.
    """
    rows: dict[str, list[int]] = defaultdict(list)
    for row, name in enumerate(names):
        rows[name].append(row)
    skills = []
    for skill, vector in zip(written, skill_vectors, strict=True):
        tools = []
        for name in skill["read"]["named_tools"]:
            if name in rows:
                same = rows[name]
                tools.append(ids[same[int(np.argmax(tool_vectors[same] @ vector))]])
        read = {key: skill["read"][key] for key in ("inputs", "outputs")}
        skills.append({"id": skill["id"], "tools": list(dict.fromkeys(tools)), **read})
    return skills


def check_links(
    skills: list[dict],
    jobs: dict[str, dict],
) -> float:
    """Return the share of skill-to-tool links that are right, counting missing ones as wrong."""
    right = total = 0
    for skill in skills:
        true, read = set(jobs[skill["id"]]["tool_ids"]), set(skill["tools"])
        right += len(true & read)
        total += len(true | read)
    logger.info(f"Skill-to-tool links right: {right / total:.1%} of {total}")
    return right / total


def messy(
    past: PastWork,
    ids: list[str],
    tool_vectors: np.ndarray,
) -> PastWork:
    """Return the past work with one tool swapped in a fifth of the requests and skills."""
    row = {tool_id: number for number, tool_id in enumerate(ids)}
    neighbour = {}
    for tool in {t for tools in past.used + [s["tools"] for s in past.skills] for t in tools}:
        scores = tool_vectors @ tool_vectors[row[tool]]
        scores[row[tool]] = -1
        neighbour[tool] = ids[int(np.argmax(scores))]
    used = swap_some_tools(past.used, neighbour, SEED)
    swapped = swap_some_tools([s["tools"] for s in past.skills], neighbour, SEED)
    skills = [s | {"tools": tools} for s, tools in zip(past.skills, swapped, strict=True)]
    return PastWork(past.texts, past.vectors, used, skills, past.skill_vectors)


def arrange(
    found: list[str],
    lists: dict[tuple[str, float], list[str]],
    settings: dict[str, dict],
) -> dict[str, list[str]]:
    """Return every method's 10 tools for one question."""
    out = {"improved tool search": found}
    for method, chosen in settings.items():
        parts = [(lists[name, low], places) for name, low, places in chosen["parts"]]
        out[method] = place(found, parts)
    live = lists["live memory", LIVE_MATCH]
    out["memory at live settings"] = list(dict.fromkeys(live + found))[: len(found)]
    return out


def choose_settings(
    learner: Learner,
    texts: list[str],
    vectors: np.ndarray,
    found: list[list[str]],
    needed: list[frozenset[str]],
) -> dict[str, dict]:
    """Pick each method's settings by full sets in the top 10 on the practice questions."""
    lists = [
        learner.lists(text, vector, top, MINIMUMS)
        for text, vector, top in zip(texts, vectors, found, strict=True)
    ]

    def score(
        parts: list[tuple[str, float, int]],
    ) -> float:
        hits = 0
        for own, top, tools in zip(lists, found, needed, strict=True):
            hits += tools <= set(place(top, [(own[name, low], n) for name, low, n in parts]))
        return hits / len(needed)

    def best(
        options: list[list[tuple[str, float, int]]],
    ) -> dict:
        # Ties go to fewer places, then to the higher minimum.
        ranked = max(options, key=lambda p: (score(p), -sum(x[2] for x in p), p[0][1]))
        return {"parts": ranked, "practice": round(score(ranked), 4)}

    settings = {
        name: best([[(name, low, n)] for low, n in product(lows, PLACES)])
        for name, lows in MINIMUMS.items()
    }
    memory_low = settings["memory"]["parts"][0][1]
    for name in list(MINIMUMS)[1:]:
        low = settings[name]["parts"][0][1]
        pairs = product(SHARED_PLACES, SHARED_PLACES)
        options = [[("memory", memory_low, m), (name, low, n)] for m, n in pairs]
        settings[f"memory, then {name}"] = best(options)
    return settings


def _load(
    args: argparse.Namespace,
) -> dict:
    """Load the questions, the search and the past work."""
    cache = args.data / "vectors"
    tools, published = load_tools(args.data)
    search = ToolSearch(tools, args.model, cache / "tools")
    questions = load_questions(args.data)
    vectors = embed([q.text for q in questions], args.model, cache / "questions")
    rows = [i for i, q in enumerate(questions) if _source(q.id) in SOURCES]
    training = load_training(args.data, published)
    training_vectors = embed([q.text for q in training], args.model, cache / "training")
    jobs = json.loads((args.data / "jobs.json").read_text(encoding="utf-8"))[:JOBS]
    written = json.loads((args.data / "skills.json").read_text(encoding="utf-8"))
    skill_texts = [f"{s['name']}: {s['description']}" for s in written]
    skill_vectors = embed(skill_texts, args.model, cache / "skills")
    names = [tools[tool_id]["name"] for tool_id in search.ids]
    skills = read_skills(written, skill_vectors, names, search.ids, search.vectors)
    return {
        "search": search,
        "questions": [questions[i] for i in rows],
        "vectors": vectors[rows],
        "training": {q.id: (q, row) for row, q in enumerate(training)},
        "training_vectors": training_vectors,
        "jobs": jobs,
        "skills": skills,
        "skill_vectors": skill_vectors,
    }


def _past_work(
    data: dict,
    jobs: int,
) -> PastWork:
    """Return the first jobs' past questions and skills."""
    wanted = data["jobs"][:jobs]
    items = [data["training"][key] for job in wanted for key in job["question_ids"]]
    names = {job["id"] for job in wanted}
    keep = [i for i, skill in enumerate(data["skills"]) if skill["id"] in names]
    return PastWork(
        [q.text for q, _ in items],
        data["training_vectors"][[row for _, row in items]],
        [sorted(q.tools) for q, _ in items],
        [data["skills"][i] for i in keep],
        data["skill_vectors"][keep],
    )


def _groups(
    question: Question,
    jobs: list[dict],
) -> dict[str, bool]:
    """Say whether the past work covers a question, and whether it is a repeated job."""
    near = [set(job["tool_ids"]) for job in jobs if question.tools & set(job["tool_ids"])]
    pairs = [set(pair) for pair in combinations(sorted(question.tools), 2)]
    return {
        "covered": any(pair <= tools for pair in pairs for tools in near),
        "repeated": any(
            len(question.tools & tools) >= SAME_JOB * len(question.tools) for tools in near
        ),
    }


def _final(
    data: dict,
    settings: dict[str, dict],
    steps: dict[str, list[str]],
    model: Path,
    output: Path,
) -> None:
    """Search the final questions once with every method and write the 10 tools of each."""
    search = data["search"]
    rows = [i for i, q in enumerate(data["questions"]) if not q.is_practice]
    minimums = {name: (settings[name]["parts"][0][1],) for name in MINIMUMS}
    clean = _past_work(data, JOBS)
    levels = {
        "5,000 jobs": Learner(clean),
        "1,500 jobs": Learner(_past_work(data, FEWER_JOBS)),
        "messy": Learner(messy(clean, search.ids, search.vectors)),
    }
    parts = sorted({part for listed in steps.values() for part in listed})
    part_vectors = dict(
        zip(parts, embed(parts, model, output.parent / "vectors" / "parts"), strict=True)
    )
    results, started = [], time.time()
    for row in rows:
        question, vector = data["questions"][row], data["vectors"][row]
        found = search.top(question.text, vector)
        result = {"id": question.id, "needed": sorted(question.tools)}
        result |= _groups(question, data["jobs"])
        for level, learner in levels.items():
            lists = learner.lists(question.text, vector, found, minimums)
            result[level] = arrange(found, lists, settings)
        if question.id in steps:
            split = [search.top(part, part_vectors[part]) for part in steps[question.id]]
            result["5,000 jobs"]["request splitting"] = merge_round_robin(split)
        results.append(result)
    learner = levels["5,000 jobs"]
    seconds = {
        name: spent if name.startswith("set up") else spent / len(rows)
        for name, spent in learner.seconds.items()
    }
    logger.info(f"Seconds, set up in all and per search: {json.dumps(seconds, indent=1)}")
    logger.info(f"{len(rows)} final questions in {time.time() - started:.0f} s")
    output.write_text(json.dumps(results) + "\n", encoding="utf-8")


def main() -> None:
    """Choose the settings, or run the final questions."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("settings", "final"))
    parser.add_argument("--data", type=Path, required=True, help="Folder holding ToolRet")
    parser.add_argument("--model", type=Path, required=True, help="Folder of the embedding model")
    parser.add_argument("--registry", type=Path, required=True, help="Improved search checkout")
    args = parser.parse_args()
    sys.path.insert(0, str(args.registry.resolve()))
    data = _load(args)
    jobs = {job["id"]: job for job in data["jobs"]}
    check_links(data["skills"], jobs)
    path = args.data / "settings.json"
    if args.stage == "final":
        settings = json.loads(path.read_text(encoding="utf-8"))
        steps = json.loads((args.data / "steps.json").read_text(encoding="utf-8"))
        _final(data, settings, steps, args.model, args.data / "final.json")
        return
    rows = [i for i, q in enumerate(data["questions"]) if q.is_practice]
    chosen = [data["questions"][i] for i in rows]
    vectors = data["vectors"][rows]
    found = [data["search"].top(q.text, v) for q, v in zip(chosen, vectors, strict=True)]
    settings = choose_settings(
        Learner(_past_work(data, JOBS)),
        [q.text for q in chosen],
        vectors,
        found,
        [q.tools for q in chosen],
    )
    plain = np.mean([q.tools <= set(top) for q, top in zip(chosen, found, strict=True)])
    logger.info(f"{len(chosen)} practice questions, improved tool search alone: {plain:.4f}")
    logger.info(json.dumps(settings, indent=1))
    path.write_text(json.dumps(settings, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

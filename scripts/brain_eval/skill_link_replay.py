#!/usr/bin/env python3
"""Replay links from skills to tools: from search over the skill's text, from use, and both.

A skill says what to do in prose and names no tools, so an agent that reads one
still has to find a tool for each step, and often picks a wrong one or skips a
step. This replay asks, without agent runs, how well a registry could link each
skill to its tools by itself:

- ``search``: split the skill's body into sentences or clauses and run each one
  through the registry's tool search, alone or after the skill's description.
  The top 1 or 2 tools per piece are the skill's links.
- ``learned``: the tools called in tasks where the agent read the skill. Each
  run counts as one user, and a tool is kept by the rule of shared use cases
  (``registry.brain.shared``): at least 3 other users, at least a third of the
  skill's reads, and no less than the tool's share of all tasks. The run being
  scored is left out.
- ``search + learned``: both.

The corpus's own skill tool lists (``tools`` on each skill) are the answer key,
used only to score: the best case of a skill declaring ``allowed_tools``.
Records hold a task's backend calls but not when the skill was read, so every
call in a task that read the skill counts; a registry would use the audit
log's times.

Steps:
1. ``map``: search every skill's pieces through the registry (needs the stack
   and client credentials); writes the map.
2. ``score``: score the links on every run's tasks; writes result.json.

Example usage:
    uv run python scripts/brain_eval/skill_link_replay.py map \\
        --client-credentials .oauth-tokens/admin-bot.json --output step-map.json
    uv run python scripts/brain_eval/skill_link_replay.py score <run>/tasks.json ... \\
        --map step-map.json --output result.json
"""

import argparse
import json
import logging
import re
import statistics
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (_SCRIPTS_DIR, _REPO_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

CORPUS_DIR: Path = _REPO_ROOT / "tests" / "fixtures" / "brain_eval"
CORE_CORPUS: Path = CORPUS_DIR / "corpus.json"
FLOWS_CORPUS: Path = CORPUS_DIR / "corpus-flows.json"
DEFAULT_REGISTRY_URL: str = "http://localhost"
GATEWAY_PREFIX: str = "airegistry-tools/"
MIN_PIECE_WORDS: int = 3
SEARCH_TOP: int = 5
TOKEN_MARGIN_SECONDS: int = 60
# The rule of shared use cases in registry.brain.shared (BRAIN_SHARED_MIN_USERS, MIN_TOOL_SHARE).
LEARN_MIN_USERS: int = 3
LEARN_MIN_SHARE: float = 1 / 3
SPLITS: tuple[str, ...] = ("sentence", "clause")
QUERIES: tuple[str, ...] = ("alone", "with_skill")
TOPS: tuple[int, ...] = (1, 2)
BEST_SEARCH: tuple[str, str] = ("clause", "with_skill")
_NUMBERED = re.compile(r"(^|\s)\d+\.\s+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_CLAUSE_BREAK = re.compile(r",\s*(?:and\s+|then\s+)?|;\s*|\s+then\s+")


class Piece(BaseModel):
    """One sentence or clause of a skill and the tools search ranked for it."""

    split: str
    text: str
    alone: list[str]
    with_skill: list[str]


class TaskRun(BaseModel):
    """One task in one run, with the fields the replay needs."""

    run: str
    corpus: str
    task_id: str
    expected_skills: list[str]
    skills_read: list[str]
    called: list[str]
    missing: list[str]
    expected: list[str]
    completed: bool


class Corpus(BaseModel):
    """A corpus's expected skills per task and its skills' declared tools and text."""

    name: str
    task_skills: dict[str, list[str]]
    declared: dict[str, set[str]]
    descriptions: dict[str, str]
    bodies: dict[str, str]


def _skill_name(
    ref: str,
) -> str:
    return ref.rsplit("/", 1)[-1]


def _union(
    links: dict[str, set[str]],
    skills: list[str],
) -> set[str]:
    out: set[str] = set()
    for skill in skills:
        out |= links.get(skill, set())
    return out


def _rate(
    part: float,
    whole: float,
) -> float:
    return round(part / whole, 3) if whole else 0.0


def _detect_corpus(
    tasks: list[dict[str, Any]],
    corpora: list[Corpus],
) -> Corpus:
    counts = [sum(task["task_id"] in corpus.task_skills for task in tasks) for corpus in corpora]
    return corpora[counts.index(max(counts))]


def _task_run(
    run: str,
    corpus: Corpus,
    task: dict[str, Any],
) -> TaskRun:
    return TaskRun(
        run=run,
        corpus=corpus.name,
        task_id=task["task_id"],
        expected_skills=corpus.task_skills[task["task_id"]],
        skills_read=sorted({_skill_name(s) for s in task.get("skills_read") or []}),
        called=list(task.get("called") or []),
        missing=list(task.get("missing") or []),
        expected=list(task.get("expected_tools") or []),
        completed=bool(task.get("completed")),
    )


def _search_tools(
    client: Any,
    query: str,
) -> list[str]:
    result = client.semantic_search(query=query, entity_types=["tool"], max_results=SEARCH_TOP)
    return [f"{tool.server_path.strip('/')}/{tool.tool_name}" for tool in result.tools[:SEARCH_TOP]]


def _search_variants() -> list[tuple[str, str, int]]:
    return [(split, query, top) for split in SPLITS for query in QUERIES for top in TOPS]


def _offers(
    runs: list[TaskRun],
    corpus: Corpus,
    step_map: dict[str, list[Piece]],
) -> dict[str, Callable[[TaskRun], set[str]]]:
    names = sorted({task.run for task in runs if task.corpus == corpus.name})
    learned = {name: learned_links(runs, corpus.name, skip_run=name) for name in names}
    top1 = search_links(step_map, *BEST_SEARCH, top=1)
    top2 = search_links(step_map, *BEST_SEARCH, top=2)
    return {
        "declared (answer key)": lambda t: _union(corpus.declared, t.expected_skills),
        "search, top 1": lambda t: _union(top1, t.expected_skills),
        "search, top 2": lambda t: _union(top2, t.expected_skills),
        "learned from use": lambda t: _union(learned[t.run], t.expected_skills),
        "search top 1 + learned": lambda t: (
            _union(top1, t.expected_skills) | _union(learned[t.run], t.expected_skills)
        ),
    }


def _score_corpus(
    runs: list[TaskRun],
    corpus: Corpus,
    step_map: dict[str, list[Piece]],
) -> dict[str, Any]:
    mine = [task for task in runs if task.corpus == corpus.name]
    read = {skill for task in mine for skill in task.skills_read}
    offers = _offers(runs, corpus, step_map)
    return {
        "runs": len({task.run for task in mine}),
        "skills_read": sorted(read & set(corpus.declared)),
        "learned_quality": link_quality(
            learned_links(runs, corpus.name, skip_run=""), corpus.declared
        ),
        "offers": {label: score_offer(runs, corpus.name, offer) for label, offer in offers.items()},
        "reading": reading_effect(runs, corpus),
    }


def _print(
    result: dict[str, Any],
) -> None:
    print("\nLink quality against the declared lists:")
    for label, quality in result["link_quality"].items():
        print(f"  {label:34s} {quality}")
    for corpus, scored in result["tasks"].items():
        print(f"\n== {corpus}: {scored['runs']} runs, skills read {len(scored['skills_read'])}")
        print(f"  learned from use, all runs: {scored['learned_quality']}")
        print(f"  reading the task's skill: {scored['reading']}")
        for label, slices in scored["offers"].items():
            cells = [
                f"{key}: listed {row['missed_listed']:.2f}, wrong {row['wrong_per_task']:.2f}"
                for key, row in slices.items()
            ]
            print(f"  {label:24s} | " + " | ".join(cells))


def _map(
    args: argparse.Namespace,
) -> int:
    from api.registry_client import RegistryClient
    from brain_eval.auth import TokenSource, load_client_credentials

    logging.getLogger("api.registry_client").setLevel(logging.WARNING)
    corpus = load_corpus(Path(args.corpus))
    source = TokenSource(load_client_credentials(Path(args.client_credentials)))
    client = RegistryClient(args.registry_url, source.token(min_seconds=TOKEN_MARGIN_SECONDS))
    step_map: dict[str, list[dict[str, Any]]] = {}
    for skill, body in corpus.bodies.items():
        step_map[skill] = []
        for split, text in pieces(body):
            client._token = source.token(min_seconds=TOKEN_MARGIN_SECONDS)
            alone = _search_tools(client, text)
            with_skill = _search_tools(client, f"{corpus.descriptions[skill]} {text}")
            piece = Piece(split=split, text=text, alone=alone, with_skill=with_skill)
            step_map[skill].append(piece.model_dump())
    Path(args.output).write_text(json.dumps(step_map, indent=2) + "\n", encoding="utf-8")
    total = sum(len(items) for items in step_map.values())
    logger.info(f"Mapped {total} pieces of {len(step_map)} skills to {args.output}")
    return 0


def _score(
    args: argparse.Namespace,
) -> int:
    corpora = [load_corpus(Path(path)) for path in args.corpus]
    runs = load_runs([Path(path) for path in args.reports], corpora)
    raw = json.loads(Path(args.map).read_text(encoding="utf-8"))
    step_map = {skill: [Piece.model_validate(p) for p in items] for skill, items in raw.items()}
    declared = corpora[-1].declared
    quality = {
        f"search {split}, {query}, top {top}": link_quality(
            search_links(step_map, split, query, top), declared
        )
        for split, query, top in _search_variants()
    }
    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "reports": sorted({task.run for task in runs}),
        "learn_min_users": LEARN_MIN_USERS,
        "learn_min_share": round(LEARN_MIN_SHARE, 3),
        "link_quality": quality,
        "tasks": {corpus.name: _score_corpus(runs, corpus, step_map) for corpus in corpora},
    }
    Path(args.output).write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    _print(result)
    return 0


def pieces(
    body: str,
) -> list[tuple[str, str]]:
    """Split a skill body into sentences, and into clauses on commas, semicolons and 'then'.

    Headings and step numbers are dropped, and so are pieces under MIN_PIECE_WORDS words.
    """
    lines = [line for line in body.splitlines() if line.strip() and not line.startswith("#")]
    text = _NUMBERED.sub(" ", " ".join(lines))
    sentences = [s.strip(" .") for s in _SENTENCE_END.split(text) if s.strip(" .")]
    out = [("sentence", s) for s in sentences if len(s.split()) >= MIN_PIECE_WORDS]
    for sentence in sentences:
        for clause in _CLAUSE_BREAK.split(sentence):
            clause = clause.strip(" .")
            if len(clause.split()) >= MIN_PIECE_WORDS:
                out.append(("clause", clause))
    return out


def load_corpus(
    path: Path,
) -> Corpus:
    """Read a corpus's expected skills per task and its skills' declared tools and text."""
    data = json.loads(path.read_text(encoding="utf-8"))
    skills = data["skills"]
    return Corpus(
        name=path.name,
        task_skills={
            task["id"]: [_skill_name(s) for s in task.get("expected_skills") or []]
            for task in data["tasks"]
        },
        declared={_skill_name(s["id"]): set(s["tools"]) for s in skills},
        descriptions={_skill_name(s["id"]): s["description"] for s in skills},
        bodies={_skill_name(s["id"]): s["body"] for s in skills},
    )


def load_runs(
    reports: list[Path],
    corpora: list[Corpus],
) -> list[TaskRun]:
    """Read every task of every report that records skill reads; each report is one user."""
    runs: list[TaskRun] = []
    for report in reports:
        tasks = json.loads(report.read_text(encoding="utf-8")).get("tasks") or []
        if not tasks or "skills_read" not in tasks[0]:
            logger.info(f"Skipping {report}: no skill reads recorded")
            continue
        corpus = _detect_corpus(tasks, corpora)
        for task in tasks:
            if task["task_id"] in corpus.task_skills:
                runs.append(_task_run(report.parent.name, corpus, task))
    return runs


def learned_links(
    runs: list[TaskRun],
    corpus: str,
    skip_run: str,
    min_users: int = LEARN_MIN_USERS,
    min_share: float = LEARN_MIN_SHARE,
) -> dict[str, set[str]]:
    """Tools called in tasks that read each skill, kept by the rule of shared use cases.

    A tool needs at least ``min_users`` runs other than ``skip_run``, a share of the
    skill's reads of at least ``min_share``, and no less than its share of all tasks.
    """
    users: dict[str, dict[str, set[str]]] = defaultdict(lambda: defaultdict(set))
    with_tool: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))
    reads: dict[str, int] = defaultdict(int)
    overall: dict[str, int] = defaultdict(int)
    pool = [task for task in runs if task.corpus == corpus and task.run != skip_run]
    for task in pool:
        called = set(task.called)
        for tool in called:
            overall[tool] += 1
        for skill in task.skills_read:
            reads[skill] += 1
            for tool in called:
                users[skill][tool].add(task.run)
                with_tool[skill][tool] += 1
    links: dict[str, set[str]] = {}
    for skill, tools in users.items():
        links[skill] = {
            tool
            for tool, runs_with in tools.items()
            if len(runs_with) >= min_users
            and with_tool[skill][tool] / reads[skill] >= max(min_share, overall[tool] / len(pool))
        }
    return links


def search_links(
    step_map: dict[str, list[Piece]],
    split: str,
    query: str,
    top: int,
) -> dict[str, set[str]]:
    """The top tools search ranked for each of a skill's pieces, gateway tools left out."""
    links: dict[str, set[str]] = defaultdict(set)
    for skill, skill_pieces in step_map.items():
        for piece in skill_pieces:
            if piece.split != split:
                continue
            ranked = piece.alone if query == "alone" else piece.with_skill
            backends = [tool for tool in ranked if not tool.startswith(GATEWAY_PREFIX)]
            links[skill] |= set(backends[:top])
    return dict(links)


def score_offer(
    runs: list[TaskRun],
    corpus: str,
    offer_for: Callable[[TaskRun], set[str]],
) -> dict[str, dict[str, float]]:
    """Share of missed tools an offer lists and its wrong tools per task, by skill read."""
    totals = {"read": [0, 0, 0, 0], "not_read": [0, 0, 0, 0]}
    for task in runs:
        if task.corpus != corpus or not task.expected_skills:
            continue
        offer = offer_for(task)
        missing = set(task.missing)
        key = "read" if set(task.skills_read) & set(task.expected_skills) else "not_read"
        row = totals[key]
        row[0] += 1
        row[1] += len(missing)
        row[2] += len(missing & offer)
        row[3] += len(offer - set(task.expected))
    return {
        key: {
            "tasks": n,
            "missed": missed,
            "missed_listed": _rate(listed, missed),
            "wrong_per_task": _rate(wrong, n),
        }
        for key, (n, missed, listed, wrong) in totals.items()
    }


def link_quality(
    links: dict[str, set[str]],
    declared: dict[str, set[str]],
) -> dict[str, float]:
    """Precision and recall of skill links against the corpus's declared tools."""
    hits = sum(len(links.get(skill, set()) & tools) for skill, tools in declared.items())
    made = sum(len(links.get(skill, set())) for skill in declared)
    total = sum(len(tools) for tools in declared.values())
    return {"links": made, "precision": _rate(hits, made), "recall": _rate(hits, total)}


def reading_effect(
    runs: list[TaskRun],
    corpus: Corpus,
) -> dict[str, Any]:
    """Completion with and without reading the task's skill, overall and within each task."""
    by_task: dict[str, dict[bool, list[bool]]] = defaultdict(lambda: {True: [], False: []})
    missed = listed = 0
    for task in runs:
        if task.corpus != corpus.name or not task.expected_skills:
            continue
        read = bool(set(task.skills_read) & set(task.expected_skills))
        by_task[task.task_id][read].append(task.completed)
        missed += len(task.missing)
        listed += len(set(task.missing) & _union(corpus.declared, task.expected_skills))
    diffs = [
        statistics.mean(v[True]) - statistics.mean(v[False])
        for v in by_task.values()
        if v[True] and v[False]
    ]
    read_all = [done for v in by_task.values() for done in v[True]]
    unread_all = [done for v in by_task.values() for done in v[False]]
    return {
        "task_runs_read": len(read_all),
        "completed_read": _rate(sum(read_all), len(read_all)),
        "task_runs_not_read": len(unread_all),
        "completed_not_read": _rate(sum(unread_all), len(unread_all)),
        "tasks_both_ways": len(diffs),
        "within_task_difference": round(statistics.mean(diffs), 3) if diffs else 0.0,
        "within_task_better": sum(d > 0 for d in diffs),
        "within_task_worse": sum(d < 0 for d in diffs),
        "missed_tools": missed,
        "missed_in_declared": _rate(listed, missed),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replay links from skills to tools: from search, from use, and both",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Example usage:")[1],
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    sub = parser.add_subparsers(dest="command", required=True)
    mapper = sub.add_parser("map", help="Search every skill's pieces through the registry")
    mapper.add_argument("--corpus", default=str(FLOWS_CORPUS), help="Corpus with the skills")
    mapper.add_argument("--registry-url", default=DEFAULT_REGISTRY_URL, help="Registry base URL")
    mapper.add_argument(
        "--client-credentials", required=True, help="Client credentials JSON for the registry"
    )
    mapper.add_argument("--output", required=True, help="Map file to write")
    scorer = sub.add_parser("score", help="Score the links on filed runs")
    scorer.add_argument("reports", nargs="+", help="tasks.json of each run, one user each")
    scorer.add_argument(
        "--corpus",
        action="append",
        default=None,
        help="Corpus of the runs; repeat for several (default: core and flows)",
    )
    scorer.add_argument("--map", required=True, help="Map file from the map step")
    scorer.add_argument("--output", required=True, help="result.json to write")
    args = parser.parse_args()
    if args.command == "score" and not args.corpus:
        args.corpus = [str(CORE_CORPUS), str(FLOWS_CORPUS)]
    return args


def main() -> int:
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    start = time.time()
    code = _map(args) if args.command == "map" else _score(args)
    logger.info(f"Completed in {time.time() - start:.1f} seconds")
    return code


if __name__ == "__main__":
    sys.exit(main())

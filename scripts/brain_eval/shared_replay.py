#!/usr/bin/env python3
"""Replay the long-flow runs through use cases shared across users, and skills as use cases.

Personal memory helps only flows the same caller ran before (finding 54). This
replay asks, without agent runs, what two additions would offer on the tasks it
cannot help: a caller's first try at a goal (round 1) and goals held out to
round 3.

- ``shared``: every other run counts as another user. Their tasks are the pool:
  each task's use case (as the agent set it) and the tools it called, in order.
  A tool is offered when past tasks of at least ``k`` distinct other users led
  to it and their use cases match the new one (the registry's hybrid score,
  ``BRAIN_USE_CASE_MIN_SCORE``). The floor stands in for the design's rule that
  a shared use case shows only once enough users joined it.
- ``skills``: each skill is a use case written in advance: its description is
  matched the same way, and the best match above the threshold offers its tools.
- ``+ second hop``: from each offered tool, the next tools that followed it in
  the pool (seen at least twice, at most 2 per tool, the rule of finding 49).
- ``personal``: the caller's own earlier rounds, as the registry does today, for
  comparison on rounds 2 and 3.

For round 1 targets the pool holds the other users' rounds 2 and 3, which use
other phrasings of the same goals; held-out goals have one phrasing, so the
other users' held-out tasks read like the target's. Every user ran the same
goals, so coverage here is a best case for how often colleagues repeat flows.

Steps:
1. ``texts``: write every use case and skill description, and embed.py; then
   ``docker exec -i <registry> /app/.venv/bin/python - < embed.py < texts.json > vectors.json``
2. ``score``: replay and score every variant.

Example usage:
    uv run python scripts/brain_eval/shared_replay.py texts <run>/tasks.json ... \\
        --output texts.json
    uv run python scripts/brain_eval/shared_replay.py score <run>/tasks.json ... \\
        --texts texts.json --vectors vectors.json --output result.json
"""

import argparse
import json
import logging
import sys
import time
from collections import Counter, defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic import BaseModel

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (_SCRIPTS_DIR, _REPO_ROOT):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from brain_eval.memory_replay import EMBED_SNIPPET  # noqa: E402
from registry.brain.memory import use_case_scores, use_case_terms  # noqa: E402
from registry.brain.schemas import SearchRecord, ToolRef  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

FLOWS_CORPUS: Path = _REPO_ROOT / "tests" / "fixtures" / "brain_eval" / "corpus-flows.json"
# The registry's use-case threshold (finding 47) and tool cap.
MIN_SCORE: float = 0.3
MAX_TOOLS: int = 8
USER_FLOORS: tuple[int, ...] = (1, 2, 3)
SKILL_THRESHOLDS: tuple[float, ...] = (0.3, 0.4, 0.5)
HOP_MIN_SEEN: int = 2
HOP_PER_TOOL: int = 2
EPOCH: datetime = datetime(2026, 1, 1, tzinfo=UTC)


class Past(BaseModel):
    """One task as memory would keep it."""

    user: int
    round: int
    held_out: bool
    use_case: str
    tools: list[str]


class Target(BaseModel):
    """One task to look up, with what it needed and what the agent called."""

    user: int
    round: int
    held_out: bool
    use_case: str
    expected: list[str]
    called: list[str]


def _dedup(
    items: list[str],
) -> list[str]:
    out: list[str] = []
    for item in items:
        if item not in out:
            out.append(item)
    return out


def _use_case(
    task: dict[str, Any],
) -> str:
    for detail in task.get("search_details") or []:
        if detail.get("use_case"):
            return str(detail["use_case"])
    return ""


def load_runs(
    reports: list[str],
) -> tuple[list[Past], list[Target]]:
    """Read each run as one user: its tasks as memory entries and as lookups."""
    pasts: list[Past] = []
    targets: list[Target] = []
    for user, report in enumerate(reports):
        for task in json.loads(Path(report).read_text(encoding="utf-8"))["tasks"]:
            use_case = _use_case(task)
            if not use_case:
                continue
            called = _dedup(task["called"])
            common = {"user": user, "round": task["round"], "held_out": task["held_out"]}
            if called:
                pasts.append(Past(**common, use_case=use_case, tools=called))
            targets.append(
                Target(**common, use_case=use_case, expected=task["expected_tools"], called=called)
            )
    return pasts, targets


def _record(
    tools: list[str],
    use_case: str,
    vectors: dict[str, list[float]],
) -> SearchRecord:
    refs = [ToolRef(route=f"/{t.split('/')[0]}", tool=t.split("/", 1)[1]) for t in tools]
    return SearchRecord(
        search_id="replay",
        caller="replay",
        created_at=EPOCH,
        vector=vectors[use_case],
        use_case_vector=vectors[use_case],
        use_case_terms=use_case_terms(use_case),
        used=refs,
        outcome="succeeded",
    )


def _scores(
    texts: list[str],
    tools: list[list[str]],
    target: str,
    vectors: dict[str, list[float]],
) -> list[float]:
    records = [_record(t, text, vectors) for text, t in zip(texts, tools, strict=True)]
    return use_case_scores(records, vectors[target], use_case_terms(target))


def offered_by_floor(
    matched: list[Past],
    floor: int,
) -> list[str]:
    """Tools that matched tasks of at least ``floor`` distinct users led to, earliest step first."""
    users: dict[str, set[int]] = defaultdict(set)
    positions: dict[str, list[int]] = defaultdict(list)
    for past in matched:
        for position, tool in enumerate(past.tools):
            users[tool].add(past.user)
            positions[tool].append(position)
    kept = [tool for tool, who in users.items() if len(who) >= floor]
    kept.sort(key=lambda tool: (-len(users[tool]), sum(positions[tool]) / len(positions[tool])))
    return kept[:MAX_TOOLS]


def next_edges(
    pool: list[Past],
) -> dict[str, list[str]]:
    """Each tool's most common next tools in the pool (finding 49's hop rule)."""
    edges: Counter[tuple[str, str]] = Counter()
    for past in pool:
        edges.update(zip(past.tools, past.tools[1:], strict=False))
    nxt: dict[str, list[str]] = defaultdict(list)
    for (first, second), count in edges.most_common():
        if count >= HOP_MIN_SEEN and len(nxt[first]) < HOP_PER_TOOL:
            nxt[first].append(second)
    return nxt


def score_offer(
    target: Target,
    offered: list[str],
) -> dict[str, float]:
    """Coverage, wrong tools and rescued misses of one lookup."""
    expected = set(target.expected)
    offer = set(offered)
    missed = expected - set(target.called)
    return {
        "offered": len(offer),
        "right": len(offer & expected),
        "coverage": len(offer & expected) / len(expected),
        "full": float(expected <= offer),
        "wrong": len(offer - expected),
        "missed": len(missed),
        "rescued": len(missed & offer),
    }


def _summary(
    rows: list[dict[str, float]],
) -> dict[str, float]:
    if not rows:
        return {}
    offered = sum(r["offered"] for r in rows)
    missed = sum(r["missed"] for r in rows)
    return {
        "tasks": len(rows),
        "coverage": round(sum(r["coverage"] for r in rows) / len(rows), 3),
        "full_flow": round(sum(r["full"] for r in rows) / len(rows), 3),
        "precision": round(sum(r["right"] for r in rows) / offered, 3) if offered else 0.0,
        "wrong_per_task": round(sum(r["wrong"] for r in rows) / len(rows), 2),
        "rescued": round(sum(r["rescued"] for r in rows) / missed, 3) if missed else 0.0,
        "lookups_with_offer": round(sum(1 for r in rows if r["offered"]) / len(rows), 3),
    }


def _slice(
    target: Target,
) -> str:
    if target.held_out:
        return "held-out"
    return f"round {target.round}"


def _shared_pool(
    target: Target,
    pasts: list[Past],
) -> list[Past]:
    others = [p for p in pasts if p.user != target.user]
    if target.held_out:
        return [p for p in others if p.held_out]
    return [p for p in others if not p.held_out and p.round != target.round]


def _personal_pool(
    target: Target,
    pasts: list[Past],
) -> list[Past]:
    return [p for p in pasts if p.user == target.user and p.round < target.round]


def _matched(
    target: Target,
    pool: list[Past],
    vectors: dict[str, list[float]],
) -> list[Past]:
    if not pool:
        return []
    scores = _scores([p.use_case for p in pool], [p.tools for p in pool], target.use_case, vectors)
    return [p for p, s in zip(pool, scores, strict=True) if s >= MIN_SCORE]


def _best_skill(
    target: Target,
    skills: list[dict[str, Any]],
    vectors: dict[str, list[float]],
    threshold: float,
) -> list[str]:
    texts = [s["description"] for s in skills]
    scores = _scores(texts, [s["tools"] for s in skills], target.use_case, vectors)
    best = max(range(len(skills)), key=lambda i: scores[i])
    return list(skills[best]["tools"]) if scores[best] >= threshold else []


def _hop(
    offered: list[str],
    edges: dict[str, list[str]],
) -> list[str]:
    extra = [n for tool in offered for n in edges.get(tool, []) if n not in offered]
    return offered + _dedup(extra)


def replay(
    pasts: list[Past],
    targets: list[Target],
    skills: list[dict[str, Any]],
    vectors: dict[str, list[float]],
) -> dict[str, dict[str, dict[str, float]]]:
    """Score every variant on every slice."""
    rows: dict[str, dict[str, list[dict[str, float]]]] = defaultdict(lambda: defaultdict(list))
    for target in targets:
        part = _slice(target)
        if target.round > 1:
            own = offered_by_floor(_matched(target, _personal_pool(target, pasts), vectors), 1)
            rows["personal"][part].append(score_offer(target, own))
        if target.round > 1 and not target.held_out:
            continue
        pool = _shared_pool(target, pasts)
        matched = _matched(target, pool, vectors)
        edges = next_edges(pool)
        for floor in USER_FLOORS:
            shared = offered_by_floor(matched, floor)
            rows[f"shared, {floor}+ users"][part].append(score_offer(target, shared))
            if floor == 3:
                hop = _hop(shared, edges)
                rows["shared, 3+ users, + second hop"][part].append(score_offer(target, hop))
        for threshold in SKILL_THRESHOLDS:
            skill = _best_skill(target, skills, vectors, threshold)
            rows[f"skills, score {threshold}"][part].append(score_offer(target, skill))
        both = _dedup(offered_by_floor(matched, 3) + _best_skill(target, skills, vectors, 0.4))
        rows["shared, 3+ users, + skills 0.4"][part].append(score_offer(target, both))
    return {
        variant: {part: _summary(r) for part, r in sorted(parts.items())}
        for variant, parts in rows.items()
    }


def _texts(
    args: argparse.Namespace,
) -> None:
    pasts, targets = load_runs(args.reports)
    skills = json.loads(Path(args.corpus).read_text(encoding="utf-8"))["skills"]
    texts = sorted({t.use_case for t in targets} | {s["description"] for s in skills})
    Path(args.output).write_text(json.dumps(texts, indent=2), encoding="utf-8")
    Path(args.output).with_name("embed.py").write_text(EMBED_SNIPPET, encoding="utf-8")
    logger.info(f"Wrote {len(texts)} texts ({len(pasts)} past tasks) and embed.py next to them")


def _print(
    results: dict[str, dict[str, dict[str, float]]],
) -> None:
    print(f"{'variant':34s} {'slice':9s} tasks cover full  prec wrong/task rescued offered")
    for variant, parts in results.items():
        for part, s in parts.items():
            print(
                f"{variant:34s} {part:9s} {s['tasks']:5d} {s['coverage']:5.2f} {s['full_flow']:4.2f} "
                f"{s['precision']:5.2f} {s['wrong_per_task']:10.2f} {s['rescued']:7.2f} "
                f"{s['lookups_with_offer']:7.2f}"
            )


def _score(
    args: argparse.Namespace,
) -> None:
    started = time.perf_counter()
    pasts, targets = load_runs(args.reports)
    skills = json.loads(Path(args.corpus).read_text(encoding="utf-8"))["skills"]
    texts = json.loads(Path(args.texts).read_text(encoding="utf-8"))
    vectors = dict(
        zip(texts, json.loads(Path(args.vectors).read_text(encoding="utf-8")), strict=True)
    )
    results = replay(pasts, targets, skills, vectors)
    Path(args.output).write_text(json.dumps(results, indent=2), encoding="utf-8")
    _print(results)
    logger.info(f"Scored {len(targets)} lookups in {time.perf_counter() - started:.1f}s")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Replay the long-flow runs through shared use cases and skills.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Example usage:")[1],
    )
    sub = parser.add_subparsers(dest="step", required=True)
    for step in ("texts", "score"):
        command = sub.add_parser(step)
        command.add_argument("reports", nargs="+", help="tasks.json of each run, one user each")
        command.add_argument("--corpus", default=str(FLOWS_CORPUS), help="Corpus with the skills")
        command.add_argument("--output", required=True, help="File to write")
        if step == "score":
            command.add_argument("--texts", required=True, help="texts.json from the texts step")
            command.add_argument("--vectors", required=True, help="vectors.json from embed.py")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    return parser.parse_args()


def main() -> int:
    """Run one step and return the exit code."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    if args.step == "texts":
        _texts(args)
    else:
        _score(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())

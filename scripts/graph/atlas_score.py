#!/usr/bin/env python3
"""Score and pair two MCP-Atlas search runs from ``atlas_search.py``.

Per task (strict: only the MCP-Atlas tool itself counts):
- full recall at 10: 1 if every gold tool is in the top 10, else 0 (primary);
- recall at 5 and at 10: the share of gold tools found;
- server recall at 5: the share of gold servers among the servers of the top 5 tools;
- skill recall at 5: the share of gold skills in the top 5 skills (tasks with one).

Each measure is paired across the two runs with a percentile bootstrap (10,000
resamples) and a sign-flip test (20,000 flips); a difference is clear only when
both agree.

Usage:
    uv run python scripts/graph/atlas_score.py \\
        .scratchpad/graph/atlas/run-tool-level.json .scratchpad/graph/atlas/run-graph.json
"""

import argparse
import json
import random
import sys
from pathlib import Path

ATLAS_DIR: Path = Path(__file__).resolve().parents[2] / ".scratchpad" / "graph" / "atlas"
BOOTSTRAP: int = 10_000
FLIPS: int = 20_000
SEED: int = 20261217


def _server(tool_id: str) -> str:
    return tool_id.rsplit("/", 1)[0]


def gold_skills(
    gold: list[str],
    skills: list[dict],
) -> list[str]:
    """The fixed rule: two shared tools, or one when the skill has two tools or fewer."""
    found = []
    for skill in skills:
        tools = {"/atlas/" + tool for tool in skill["tools"]}
        shared = len(set(gold) & tools)
        if shared >= 2 or (shared >= 1 and len(tools) <= 2):
            found.append(skill["name"])
    return found


def task_scores(
    gold: list[str],
    tools: list[str],
    skills: list[str],
    gold_skill_names: list[str],
) -> dict[str, float | None]:
    """Return every measure for one task's ranked tools and skills."""
    wanted = set(gold)
    servers = {_server(tool) for tool in gold}
    top5_servers = {_server(tool) for tool in tools[:5]}
    scores: dict[str, float | None] = {
        "full_recall_10": float(wanted <= set(tools[:10])),
        "recall_5": len(wanted & set(tools[:5])) / len(wanted),
        "recall_10": len(wanted & set(tools[:10])) / len(wanted),
        "server_recall_5": len(servers & top5_servers) / len(servers),
        "skill_recall_5": None,
    }
    if gold_skill_names and skills:
        scores["skill_recall_5"] = len(set(gold_skill_names) & set(skills[:5])) / len(
            gold_skill_names
        )
    return scores


def _bootstrap(diffs: list[float], rng: random.Random) -> tuple[float, float]:
    n = len(diffs)
    means = sorted(sum(rng.choice(diffs) for _ in range(n)) / n for _ in range(BOOTSTRAP))
    return means[int(0.025 * BOOTSTRAP)], means[int(0.975 * BOOTSTRAP) - 1]


def _sign_flip(diffs: list[float], rng: random.Random) -> float:
    observed = abs(sum(diffs))
    nonzero = [d for d in diffs if d]
    if not nonzero:
        return 1.0
    hits = 0
    for _ in range(FLIPS):
        total = sum(d if rng.random() < 0.5 else -d for d in nonzero)
        hits += abs(total) >= observed - 1e-12
    return (hits + 1) / (FLIPS + 1)


def _per_task(run: dict, tasks: list[dict], skills: list[dict], mode: str) -> dict[str, dict]:
    out = {}
    for task in tasks:
        result = run["results"][task["id"]]
        skill_key = "step_skills" if mode == "steps" else "whole_skills"
        out[task["id"]] = task_scores(
            task["gold"], result[mode], result[skill_key], gold_skills(task["gold"], skills)
        )
    return out


def compare(a: dict, b: dict, tasks: list[dict], skills: list[dict]) -> list[dict]:
    """Pair run B against run A on every measure and both query modes."""
    rows = []
    for mode in ("steps", "whole"):
        sa, sb = _per_task(a, tasks, skills, mode), _per_task(b, tasks, skills, mode)
        for measure in (
            "full_recall_10",
            "recall_5",
            "recall_10",
            "server_recall_5",
            "skill_recall_5",
        ):
            pairs = [
                (sa[t][measure], sb[t][measure])
                for t in sa
                if sa[t][measure] is not None and sb[t][measure] is not None
            ]
            if not pairs:
                continue
            rng = random.Random(SEED)  # nosec B311 - resampling, not security
            diffs = [y - x for x, y in pairs]
            low, high = _bootstrap(diffs, rng)
            rows.append(
                {
                    "mode": mode,
                    "measure": measure,
                    "n": len(pairs),
                    "a": sum(x for x, _ in pairs) / len(pairs),
                    "b": sum(y for _, y in pairs) / len(pairs),
                    "low": low,
                    "high": high,
                    "p": _sign_flip(diffs, rng),
                    "b_wins": sum(d > 0 for d in diffs),
                    "a_wins": sum(d < 0 for d in diffs),
                }
            )
    return rows


def main() -> int:
    """Print the paired table."""
    parser = argparse.ArgumentParser(description="Pair two MCP-Atlas search runs")
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--tasks", type=Path, default=ATLAS_DIR / "tasks.json")
    parser.add_argument("--skills", type=Path, default=ATLAS_DIR / "skills.json")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    a = json.loads(args.baseline.read_text(encoding="utf-8"))
    b = json.loads(args.candidate.read_text(encoding="utf-8"))
    split = a["settings"]["split"]
    tasks = [
        task
        for task in json.loads(args.tasks.read_text(encoding="utf-8"))["tasks"]
        if task["split"] == split
    ]
    skills = json.loads(args.skills.read_text(encoding="utf-8"))
    rows = compare(a, b, tasks, skills)
    if args.json:
        print(json.dumps(rows, indent=1))
        return 0
    print(f"A = {args.baseline.name}, B = {args.candidate.name}, split {split}")
    print(
        f"{'mode':6s} {'measure':16s} {'n':>4s} {'A':>6s} {'B':>6s} {'B-A':>7s}  95% interval       p      B wins A wins"
    )
    for r in rows:
        print(
            f"{r['mode']:6s} {r['measure']:16s} {r['n']:4d} {r['a']:6.3f} {r['b']:6.3f} "
            f"{r['b'] - r['a']:+7.3f}  [{r['low']:+.3f}, {r['high']:+.3f}]  {r['p']:.4f} {r['b_wins']:6d} {r['a_wins']:6d}"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())

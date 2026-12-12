"""Finding 55: what a tool -> next tool hop would add on the long-flow runs.

Edges come from each run's own rounds 1 and 2 (the caller's history), deduplicated
call order, kept when seen at least twice, at most 2 next tools per tool (the rule
of finding 49). Run from the worktree root.
"""

import json
from collections import Counter, defaultdict
from pathlib import Path

RUNS = Path("evaluations/knowledge-graph-search/runs")


def _dedup(seq: list[str]) -> list[str]:
    out: list[str] = []
    for item in seq:
        if item not in out:
            out.append(item)
    return out


def _next_edges(tasks: list[dict]) -> dict[str, list[str]]:
    edges: Counter = Counter()
    for task in tasks:
        if task["round"] < 3:
            calls = _dedup(task["called"])
            edges.update(zip(calls, calls[1:]))
    nxt: dict[str, list[str]] = defaultdict(list)
    for (a, b), count in edges.most_common():
        if count >= 2 and len(nxt[a]) < 2:
            nxt[a].append(b)
    return nxt


def main() -> None:
    repeated: Counter = Counter()
    held: Counter = Counter()
    for arm in "bc":
        for n in (1, 2, 3):
            tasks = json.loads(
                (RUNS / f"2026-12-06-flows-arm-{arm}-{n}" / "tasks.json").read_text(encoding="utf-8")
            )["tasks"]
            nxt = _next_edges(tasks)
            for task in tasks:
                expected = set(task["expected_tools"])
                if task["held_out"]:
                    reached = set(task["called"]) & expected
                    offered = {b for a in reached for b in nxt.get(a, [])} - reached
                    held["tasks"] += 1
                    held["missed by the agent"] += len(expected - reached)
                    held["hop from reached tools adds"] += len(offered)
                    held["of them right"] += len(offered & expected)
                    first = task["expected_tools"][0]
                    walk: set[str] = set()
                    frontier = [first]
                    for _ in range(4):
                        frontier = [b for a in frontier for b in nxt.get(a, []) if b not in walk and b != first]
                        walk |= set(frontier)
                    held["flow steps after the first"] += len(expected) - 1
                    held["walk from first step: right"] += len(walk & expected)
                    held["walk from first step: wrong"] += len(walk - expected)
                elif arm == "c" and task["round"] == 3:
                    first_hop = {x for d in task["search_details"] for x in (d.get("added") or [])}
                    offered = {b for a in first_hop for b in nxt.get(a, [])} - first_hop
                    repeated["tasks"] += 1
                    repeated["expected"] += len(expected)
                    repeated["one hop offers right"] += len(first_hop & expected)
                    repeated["second hop adds"] += len(offered)
                    repeated["of them right"] += len(offered & expected)
    print("repeated goals, round 3, arm C:", dict(repeated))
    print("held-out goals, all six runs:", dict(held))


if __name__ == "__main__":
    main()

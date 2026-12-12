"""Correct tool selection per setup, paired by task over three runs each, for the merge decision.

Per task run: recall = share of the task's expected tools the agent called; copy = 1 if it
called any tool on a look-alike copy server; writes = distinct unrequested writes; completed.
Each task's score is its mean over the setup's three runs; differences use the eval's paired
bootstrap (brain_eval.metrics.paired_bootstrap, seed 0).
"""
import json, statistics, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, "scripts")
from brain_eval.metrics import paired_bootstrap

R = Path("evaluations/knowledge-graph-search/runs")
base = json.loads(Path("tests/fixtures/brain_eval/corpus-enterprise.json").read_text(encoding="utf-8"))
padded = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
REAL = {s["name"] for s in base["servers"]}
COPIES = {s["name"] for s in padded["servers"] if s.get("padding") and any(s["name"].startswith(r + "-") for r in REAL)}
WRITES = {f"{s['name']}/{t['name']}" for s in padded["servers"] for t in s["tools"] if t.get("read_only") is False}
SETUPS = {
    "5000": {"upstream tool, server-level": "scale-5000-upstream-tool", "server-level": "scale-5000-arm-a",
             "tool-level": "scale-5000-arm-b", "tool-level + memory": "scale-5000-arm-c",
             "tool-level + memory + links": "scale-5000-arm-cl"},
    "unpadded": {"server-level": "plain-arm-a", "tool-level": "skill-links-arm-b",
                 "tool-level + memory": "skill-links-arm-c", "tool-level + memory + links": "skill-links-arm-cl"},
}
PAIRS = [("upstream tool, server-level", "server-level", "the new search_registry tool"),
         ("server-level", "tool-level", "tool-level search (KG)"),
         ("tool-level", "tool-level + memory", "memory"),
         ("tool-level + memory", "tool-level + memory + links", "skill links"),
         ("upstream tool, server-level", "tool-level", "new tool + tool-level search"),
         ("upstream tool, server-level", "tool-level + memory", "everything except links"),
         ("upstream tool, server-level", "tool-level + memory + links", "everything")]
METRICS = [("recall", "Needed tools called", +1), ("completed", "Completion", +1),
           ("copy", "Task runs calling a copy", -1), ("writes", "Unrequested writes per task", -1)]


def _score(task):
    expected = set(task["expected_tools"]); called = set(task["called"])
    return {"recall": len(expected & called) / len(expected),
            "completed": float(task["completed"]),
            "copy": float(any(c.split("/", 1)[0] in COPIES for c in called)),
            "writes": float(len([c for c in called if c in WRITES and c not in expected]))}


def _load(prefix):
    per_task = defaultdict(lambda: defaultdict(list))
    for n in (1, 2, 3):
        path = R / f"2026-12-11-{prefix}-{n}" / "tasks.json"
        if not path.exists():
            return None
        for task in json.loads(path.read_text(encoding="utf-8"))["tasks"]:
            for key, value in _score(task).items():
                per_task[task["task_id"]][key].append(value)
    return {tid: {k: statistics.fmean(v) for k, v in m.items()} for tid, m in per_task.items()}


for size, setups in SETUPS.items():
    data = {name: _load(prefix) for name, prefix in setups.items()}
    print(f"\n### {size}: means (three runs each, 44 tasks)")
    for name, d in data.items():
        if d is None:
            print(f"  {name:30} (not run yet)"); continue
        print(f"  {name:30} " + "  ".join(f"{label} {statistics.fmean(t[key] for t in d.values()):.3f}" for key, label, _ in METRICS))
    print(f"\n### {size}: paired differences (B - A), 95% interval, tasks better / worse")
    for a, b, what in PAIRS:
        if a not in data or b not in data or data[a] is None or data[b] is None:
            continue
        ids = sorted(set(data[a]) & set(data[b]))
        print(f"  {what}: {a} -> {b} (n={len(ids)})")
        for key, label, sign in METRICS:
            sa = [data[a][i][key] for i in ids]; sb = [data[b][i][key] for i in ids]
            p = paired_bootstrap(sa, sb)
            better = sum(1 for x, y in zip(sa, sb) if (y - x) * sign > 1e-9)
            worse = sum(1 for x, y in zip(sa, sb) if (y - x) * sign < -1e-9)
            clear = "  CLEAR" if (p.ci_low > 0 if sign > 0 else p.ci_high < 0) else ("  WORSE" if (p.ci_high < 0 if sign > 0 else p.ci_low > 0) else "")
            print(f"    {label:30} {p.mean_a:.3f} -> {p.mean_b:.3f}  {p.mean_difference:+.3f} [{p.ci_low:+.3f}, {p.ci_high:+.3f}]  {better}/{worse}{clear}")

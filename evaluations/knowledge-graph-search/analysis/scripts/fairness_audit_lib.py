"""Fairness audit of the brain eval's statistics. Run from the worktree: python fairness_audit.py <scratchpad>."""
import json, math, random, re, statistics, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, "scripts")
from brain_eval.compare_runs import compare, merge_task_reports
from brain_eval.metrics import paired_bootstrap

R = Path("evaluations/knowledge-graph-search/runs")
OUT = Path(sys.argv[1])
def three(p): return [f"{p}-{n}" for n in (1, 2, 3)]

def report(names):
    reps = [json.loads((R / n / "tasks.json").read_text(encoding="utf-8")) for n in names]
    return reps[0] if len(reps) == 1 else merge_task_reports(reps)

def value(task, metric):
    exp = set(task["expected_tools"]); called = task.get("called") or []
    if metric == "completed": return float(task["completed"])
    if metric == "needed_tools": return len(exp & set(called)) / len(exp) if exp else 1.0
    if metric == "calls": return float(len(called))
    if metric == "distinct_calls": return float(len(set(called)))
    if metric == "precision": return len(exp & set(called)) / len(set(called)) if called else 0.0
    raise ValueError(metric)

def per_task(names, metric):
    runs = defaultdict(list)
    for n in names:
        for t in json.loads((R / n / "tasks.json").read_text(encoding="utf-8"))["tasks"]:
            runs[t["task_id"]].append(value(t, metric))
    return {k: statistics.fmean(v) for k, v in runs.items()}

def diffs(a_names, b_names, metric):
    a, b = per_task(a_names, metric), per_task(b_names, metric)
    ids = sorted(set(a) & set(b))
    return [b[i] - a[i] for i in ids], [a[i] for i in ids], [b[i] for i in ids]

def sign_flip_p(d, n_iter=20000, seed=0):
    rng = random.Random(seed); n = len(d); obs = abs(sum(d) / n); hits = 0
    for _ in range(n_iter):
        if abs(sum(x if rng.random() < 0.5 else -x for x in d) / n) >= obs - 1e-12: hits += 1
    return (hits + 1) / (n_iter + 1)

def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); adj = [0.0] * len(ps); run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - rank) * ps[i])); adj[i] = run
    return adj


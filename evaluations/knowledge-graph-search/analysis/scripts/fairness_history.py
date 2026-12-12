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


EXPERIMENTS = [
    ("tool", "use_case on search_registry, short tasks, tool-level search, brain off (finding 51)", ["2026-12-06-lc-fixed-arm-b-0"], three("2026-12-06-lc-uc-arm-b")),
    ("tool", "use_case on search_registry, 5,000 look-alike tools, server-level search, brain off", three("2026-12-11-scale-5000-upstream-tool"), three("2026-12-11-scale-5000-arm-a")),
    ("tool", "use_case on search_registry, 5,000 look-alike tools, tool-level search, brain off", three("2026-12-11-scale-5000-upstream-tool-b"), three("2026-12-11-scale-5000-arm-b")),
    ("tool", "'do not stop before the last step' sentence, long flows, brain off (finding 59)", three("2026-12-06-flows-arm-b"), three("2026-12-10-flows-sentence-arm-b")),
    ("kg", "tool-level search, core corpus 222 tasks, nemotron (finding 32)", ["2026-12-03-gateway-realistic-arm-a"], ["2026-12-03-gateway-realistic-arm-b"]),
    ("kg", "tool-level search, extended corpus 284 tasks, nemotron (finding 35)", ["2026-12-04-corpus-v2-arm-a"], ["2026-12-03-corpus-v2-arm-b"]),
    ("kg", "tool-level search, enterprise pack, gemma (today)", three("2026-12-11-plain-arm-a"), three("2026-12-11-skill-links-arm-b")),
    ("kg", "tool-level search, enterprise pack at 5,000 look-alike tools, gemma (today)", three("2026-12-11-scale-5000-arm-a"), three("2026-12-11-scale-5000-arm-b")),
    ("memory", "memory, extended corpus hidden tasks, nemotron (finding 42)", ["2026-12-04-docs-text-arm-b", "2026-12-03-corpus-v2-arm-b", "2026-12-05-brain-arm-b-hidden-3"], three("2026-12-04-brain-arm-c")),
    ("memory", "memory, short tasks learning curve, query key (finding 45)", three("2026-12-05-lc-arm-b"), three("2026-12-05-lc-arm-c")),
    ("memory", "memory, short tasks learning curve, use_case key (finding 51)", three("2026-12-06-lc-uc-arm-b"), three("2026-12-06-lc-uc-arm-c")),
    ("memory", "memory, long cross-server flows (finding 54)", three("2026-12-06-flows-arm-b"), three("2026-12-06-flows-arm-c")),
    ("memory", "memory, long cross-server flows, current description (finding 59)", three("2026-12-10-flows-sentence-arm-b"), three("2026-12-10-flows-sentence-arm-c")),
    ("memory", "memory, long cross-server flows at 5,000 look-alike tools (tonight)", three("2026-12-11-flows-5000-arm-b"), three("2026-12-11-flows-5000-arm-c")),
    ("memory", "memory, enterprise pack (today)", three("2026-12-11-skill-links-arm-b"), three("2026-12-11-skill-links-arm-c")),
    ("memory", "memory, enterprise pack at 5,000 look-alike tools (today)", three("2026-12-11-scale-5000-arm-b"), three("2026-12-11-scale-5000-arm-c")),
]

EXPERIMENTS += [
    ("links", "skill links, enterprise pack unpadded (finding 64/65)", three("2026-12-11-skill-links-arm-c"), three("2026-12-11-skill-links-arm-cl")),
    ("links", "skill links, brain off, enterprise pack unpadded", three("2026-12-11-skill-links-arm-b"), three("2026-12-11-skill-links-arm-bl")),
    ("links", "skill links, enterprise pack at 5,000 tools (finding 65)", three("2026-12-11-scale-5000-arm-c"), three("2026-12-11-scale-5000-arm-cl")),
]
rows = []
for q, label, a, b in EXPERIMENTS:
    for metric in ("needed_tools", "completed"):
        d, xa, xb = diffs(a, b, metric)
        pb = paired_bootstrap(xa, xb); p = sign_flip_p(d)
        nz = sum(1 for x in d if abs(x) > 1e-9)
        boot_clear = pb.ci_low > 0 or pb.ci_high < 0
        verdict = "both" if boot_clear and p < 0.05 else ("BOOTSTRAP ONLY" if boot_clear else ("p only" if p < 0.05 else ""))
        rows.append(f"[{q}] {label} | {metric} | {pb.mean_difference:+.3f} [{pb.ci_low:+.3f}, {pb.ci_high:+.3f}] | tasks that differ {nz}/{len(d)} | p {p:.4f} | {verdict}")
for r in rows: print(r)
(OUT / "fairness_history.txt").write_text("\n".join(rows) + "\n", encoding="utf-8")

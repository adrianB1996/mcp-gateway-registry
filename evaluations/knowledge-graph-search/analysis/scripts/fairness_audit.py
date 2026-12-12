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

lines = []
def out(s=""): print(s); lines.append(s)

# 1. A/A calibration on replicate runs of one configuration
groups = defaultdict(dict)
for d in R.iterdir():
    m = re.match(r"^(.*)-([123])$", d.name)
    if m and (d / "tasks.json").exists(): groups[m.group(1)][int(m.group(2))] = d.name
groups = {k: v for k, v in groups.items() if set(v) == {1, 2, 3}}
out(f"## 1. A/A: replicate runs of one setup compared with each other ({len(groups)} setups with three runs)")
counts = defaultdict(lambda: [0, 0]); sds = defaultdict(list); flagged = []
for g, runs in sorted(groups.items()):
    for metric in ("completed", "needed_tools"):
        means = [statistics.fmean(per_task([runs[i]], metric).values()) for i in (1, 2, 3)]
        sds[metric].append(statistics.stdev(means))
        for i, j in ((1, 2), (1, 3), (2, 3)):
            o = compare(report([runs[i]]), report([runs[j]]), metric).overall
            counts[(metric, "1v1")][1] += 1
            if o.ci_low > 0 or o.ci_high < 0: counts[(metric, "1v1")][0] += 1; flagged.append(f"{g} {i}v{j} {metric} {o.difference:+.3f} [{o.ci_low:+.3f}, {o.ci_high:+.3f}]")
        for i in (1, 2, 3):
            rest = [runs[k] for k in (1, 2, 3) if k != i]
            o = compare(report([runs[i]]), report(rest), metric).overall
            counts[(metric, "1v2")][1] += 1
            if o.ci_low > 0 or o.ci_high < 0: counts[(metric, "1v2")][0] += 1
for (metric, kind), (k, n) in sorted(counts.items()):
    out(f"  {metric:13} {kind}: {k} of {n} intervals exclude zero ({100 * k / n:.1f}%; 5% expected)")
for metric in ("completed", "needed_tools"):
    out(f"  run-to-run SD of a setup's mean, {metric}: median {statistics.median(sds[metric]):.3f}, max {max(sds[metric]):.3f}")
out("  setups: " + ", ".join(sorted(groups)))
out("  flagged pairs: " + ("; ".join(flagged) if flagged else "none"))

# 2. Decision comparisons: bootstrap vs sign-flip p, Holm, and effort/precision
DEC = [
    ("pre", "tool change, server-level, 5000", three("2026-12-11-scale-5000-upstream-tool"), three("2026-12-11-scale-5000-arm-a")),
    ("pre", "tool-level vs server-level, 5000", three("2026-12-11-scale-5000-arm-a"), three("2026-12-11-scale-5000-arm-b")),
    ("pre", "memory, enterprise pack, 5000", three("2026-12-11-scale-5000-arm-b"), three("2026-12-11-scale-5000-arm-c")),
    ("pre", "skill links, 5000", three("2026-12-11-scale-5000-arm-c"), three("2026-12-11-scale-5000-arm-cl")),
    ("pre", "upstream as shipped vs tool-level + memory, 5000", three("2026-12-11-scale-5000-upstream-tool"), three("2026-12-11-scale-5000-arm-c")),
    ("added", "memory, long flows, 5000", three("2026-12-11-flows-5000-arm-b"), three("2026-12-11-flows-5000-arm-c")),
    ("added", "tool change, tool-level, 5000", three("2026-12-11-scale-5000-upstream-tool-b"), three("2026-12-11-scale-5000-arm-b")),
]
out(); out("## 2. Decision comparisons: needed tools called, bootstrap interval, sign-flip p, Holm")
rows = []
for kind, label, a, b in DEC:
    for metric in ("needed_tools", "completed"):
        d, xa, xb = diffs(a, b, metric)
        pb = paired_bootstrap(xa, xb); p = sign_flip_p(d)
        rows.append((kind, label, metric, pb, p))
for scope, sel in (("pre-stated family (5 tests, needed tools)", lambda r: r[0] == "pre" and r[2] == "needed_tools"),
                   ("all 7 decision tests, needed tools", lambda r: r[2] == "needed_tools"),
                   ("all 7 decision tests, completion", lambda r: r[2] == "completed")):
    chosen = [r for r in rows if sel(r)]; adj = holm([r[4] for r in chosen])
    out(f"  {scope}:")
    for r, a in zip(chosen, adj):
        pb = r[3]
        out(f"    {r[1]:48} {pb.mean_difference:+.3f} [{pb.ci_low:+.3f}, {pb.ci_high:+.3f}]  p {r[4]:.4f}  Holm {a:.4f}{'  holds' if a < 0.05 else ''}")

out(); out("## 3. Does the winner just call more tools? (per task, mean over runs; difference B - A)")
for kind, label, a, b in DEC:
    parts = []
    for metric in ("calls", "distinct_calls", "precision"):
        d, xa, xb = diffs(a, b, metric); pb = paired_bootstrap(xa, xb)
        parts.append(f"{metric} {pb.mean_a:.2f}->{pb.mean_b:.2f} ({pb.mean_difference:+.2f} [{pb.ci_low:+.2f}, {pb.ci_high:+.2f}])")
    out(f"  {label}: " + "; ".join(parts))

# 4. Schedule and setup of each decision comparison
def meta(name):
    text = (R / name / "run.md").read_text(encoding="utf-8")
    get = lambda key: (re.search(rf"^\| {re.escape(key)} \| (.+?) \|$", text, re.M) or [None, "?"])[1]
    tasks = json.loads((R / name / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    return min(t["started_at"] for t in tasks), max(t["finished_at"] for t in tasks), get("Image, registry")[-14:-1], get("Image, mcpgw-server")[-14:-1]
out(); out("## 4. Schedule: were the arms interleaved, and did images match?")
for kind, label, a, b in DEC:
    ma, mb = [meta(n) for n in a], [meta(n) for n in b]
    a_start, a_end = min(m[0] for m in ma), max(m[1] for m in ma); b_start, b_end = min(m[0] for m in mb), max(m[1] for m in mb)
    inter = a_start < b_end and b_start < a_end
    regs = {m[2] for m in ma + mb}
    out(f"  {label}: A {a_start[5:16]} to {a_end[11:16]}, B {b_start[5:16]} to {b_end[11:16]}; {'interleaved' if inter else 'run in separate blocks'}; registry images {len(regs)}")

# 5. Pooled: fixed effect against random effects (DerSimonian-Laird)
FAM = {
    "tool-level vs server-level search": [(["2026-12-03-gateway-realistic-arm-a"], ["2026-12-03-gateway-realistic-arm-b"]), (["2026-12-04-corpus-v2-arm-a"], ["2026-12-03-corpus-v2-arm-b"]), (three("2026-12-11-plain-arm-a"), three("2026-12-11-skill-links-arm-b")), (three("2026-12-11-scale-5000-arm-a"), three("2026-12-11-scale-5000-arm-b"))],
    "memory, long flows": [(three("2026-12-06-flows-arm-b"), three("2026-12-06-flows-arm-c")), (three("2026-12-10-flows-sentence-arm-b"), three("2026-12-10-flows-sentence-arm-c")), (three("2026-12-11-flows-5000-arm-b"), three("2026-12-11-flows-5000-arm-c"))],
    "search_registry change": [(["2026-12-06-lc-fixed-arm-b-0"], three("2026-12-06-lc-uc-arm-b")), (three("2026-12-11-scale-5000-upstream-tool"), three("2026-12-11-scale-5000-arm-a")), (three("2026-12-11-scale-5000-upstream-tool-b"), three("2026-12-11-scale-5000-arm-b"))],
    "memory, short or enterprise tasks": [(["2026-12-04-docs-text-arm-b", "2026-12-03-corpus-v2-arm-b", "2026-12-05-brain-arm-b-hidden-3"], three("2026-12-04-brain-arm-c")), (three("2026-12-05-lc-arm-b"), three("2026-12-05-lc-arm-c")), (three("2026-12-06-lc-uc-arm-b"), three("2026-12-06-lc-uc-arm-c")), (three("2026-12-11-skill-links-arm-b"), three("2026-12-11-skill-links-arm-c")), (three("2026-12-11-scale-5000-arm-b"), three("2026-12-11-scale-5000-arm-c"))],
}
out(); out("## 5. Pooled estimates: fixed effect against random effects")
for fam, pairs in FAM.items():
    for metric in ("completed", "needed_tools"):
        est = []
        for a, b in pairs:
            d, _, _ = diffs(a, b, metric); m = statistics.fmean(d); se = statistics.stdev(d) / math.sqrt(len(d)); est.append((m, se))
        w = [1 / s ** 2 for _, s in est]; fixed = sum(wi * m for wi, (m, _) in zip(w, est)) / sum(w); fse = math.sqrt(1 / sum(w))
        q = sum(wi * (m - fixed) ** 2 for wi, (m, _) in zip(w, est)); k = len(est)
        tau2 = max(0.0, (q - (k - 1)) / (sum(w) - sum(x * x for x in w) / sum(w)))
        wr = [1 / (s ** 2 + tau2) for _, s in est]; rand = sum(wi * m for wi, (m, _) in zip(wr, est)) / sum(wr); rse = math.sqrt(1 / sum(wr))
        out(f"  {fam}, {metric}: fixed {fixed:+.3f} [{fixed - 1.96 * fse:+.3f}, {fixed + 1.96 * fse:+.3f}]; random {rand:+.3f} [{rand - 1.96 * rse:+.3f}, {rand + 1.96 * rse:+.3f}]; Q {q:.2f} on {k - 1} df, tau {math.sqrt(tau2):.3f}")

(OUT / "fairness_audit.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

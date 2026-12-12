"""Fixed-effect (inverse-variance) pooled estimate over independent paired comparisons.

Each comparison's standard error is sd(per-task differences) / sqrt(n), from the same per-task
means as history.py. Supporting evidence only: added after the per-experiment results were seen.
"""
import json, math, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(sys.argv[1])))
import importlib.util
spec = importlib.util.spec_from_file_location("history_mod", Path(sys.argv[1]) / "history.py")
R = Path("evaluations/knowledge-graph-search/runs")
from collections import defaultdict

def load(names):
    per = defaultdict(lambda: defaultdict(list))
    for name in names:
        for t in json.loads((R / name / "tasks.json").read_text(encoding="utf-8"))["tasks"]:
            e = set(t["expected_tools"])
            per[t["task_id"]]["recall"].append(len(e & set(t["called"])) / len(e))
            per[t["task_id"]]["completed"].append(float(t["completed"]))
    return {k: {m: statistics.fmean(v) for m, v in d.items()} for k, d in per.items()}

def three(p): return [f"{p}-{n}" for n in (1, 2, 3)]
SETS = {
    "tool-level vs server-level search": [
        (["2026-12-03-gateway-realistic-arm-a"], ["2026-12-03-gateway-realistic-arm-b"]),
        (["2026-12-04-corpus-v2-arm-a"], ["2026-12-03-corpus-v2-arm-b"]),
        (three("2026-12-11-plain-arm-a"), three("2026-12-11-skill-links-arm-b")),
        (three("2026-12-11-scale-5000-arm-a"), three("2026-12-11-scale-5000-arm-b"))],
    "memory, long cross-server flows": [
        (three("2026-12-06-flows-arm-b"), three("2026-12-06-flows-arm-c")),
        (three("2026-12-10-flows-sentence-arm-b"), three("2026-12-10-flows-sentence-arm-c")),
        (three("2026-12-11-flows-5000-arm-b"), three("2026-12-11-flows-5000-arm-c"))],
    "search_registry change (use_case), brain off": [
        (["2026-12-06-lc-fixed-arm-b-0"], three("2026-12-06-lc-uc-arm-b")),
        (three("2026-12-11-scale-5000-upstream-tool"), three("2026-12-11-scale-5000-arm-a")),
        (three("2026-12-11-scale-5000-upstream-tool-b"), three("2026-12-11-scale-5000-arm-b"))],
    "memory, short or enterprise tasks (no long flows)": [
        (["2026-12-04-docs-text-arm-b", "2026-12-03-corpus-v2-arm-b", "2026-12-05-brain-arm-b-hidden-3"], three("2026-12-04-brain-arm-c")),
        (three("2026-12-05-lc-arm-b"), three("2026-12-05-lc-arm-c")),
        (three("2026-12-06-lc-uc-arm-b"), three("2026-12-06-lc-uc-arm-c")),
        (three("2026-12-11-skill-links-arm-b"), three("2026-12-11-skill-links-arm-c")),
        (three("2026-12-11-scale-5000-arm-b"), three("2026-12-11-scale-5000-arm-c"))],
}
for label, pairs in SETS.items():
    for metric in ("recall", "completed"):
        ests = []
        for a_runs, b_runs in pairs:
            if not all((R / n / 'tasks.json').exists() for n in a_runs + b_runs):
                continue
            a, b = load(a_runs), load(b_runs)
            ids = sorted(set(a) & set(b))
            d = [b[i][metric] - a[i][metric] for i in ids]
            ests.append((statistics.fmean(d), statistics.stdev(d) / math.sqrt(len(d))))
        w = [1 / se ** 2 for _, se in ests]
        mean = sum(wi * m for wi, (m, _) in zip(w, ests)) / sum(w)
        se = 1 / math.sqrt(sum(w))
        q = sum(wi * (m - mean) ** 2 for wi, (m, _) in zip(w, ests))
        name = "needed tools called" if metric == "recall" else "completion"
        print(f"{label}, {name}: pooled {mean:+.3f} [{mean - 1.96 * se:+.3f}, {mean + 1.96 * se:+.3f}] over {len(ests)} comparisons; "
              f"each {', '.join(f'{m:+.3f}' for m, _ in ests)}; heterogeneity Q {q:.2f} on {len(ests) - 1} df")

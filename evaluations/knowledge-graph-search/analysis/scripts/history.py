"""Every paired comparison in the eval history that bears on the merge decision, scored alike.

Per task run: needed tools called (share of the task's expected tools the agent called) and
completed. Each task's score is its mean over that arm's runs; tasks are paired by id over the
tasks both arms ran; scored with compare_runs.compare (needed_tools and completed), as the CLI does.
"""
import json, statistics, sys
from collections import defaultdict
from pathlib import Path
sys.path.insert(0, "scripts")
from brain_eval.compare_runs import compare, merge_task_reports

R = Path("evaluations/knowledge-graph-search/runs")
def runs(*names): return list(names)
def three(prefix): return [f"{prefix}-{n}" for n in (1, 2, 3)]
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


def _load(names):
    paths = [R / name / "tasks.json" for name in names]
    if not all(path.exists() for path in paths):
        return None
    reports = [json.loads(path.read_text(encoding="utf-8")) for path in paths]
    return reports[0] if len(reports) == 1 else merge_task_reports(reports)


rows = []
for question, label, a_runs, b_runs in EXPERIMENTS:
    a, b = _load(a_runs), _load(b_runs)
    if a is None or b is None:
        print(f"[{question}] {label}: not available yet"); continue
    out = {"question": question, "label": label, "runs": f"{len(a_runs)} vs {len(b_runs)}"}
    for key, metric in (("recall", "needed_tools"), ("completed", "completed")):
        o = compare(a, b, metric).overall
        out["tasks"] = o.n
        out[key] = (o.mean_a, o.mean_b, o.difference, o.ci_low, o.ci_high, o.wins_b, o.wins_a)
    rows.append(out)
    def fmt(v):
        flag = " CLEAR" if v[3] > 0 else (" WORSE" if v[4] < 0 else "")
        return f"{v[0]:.3f} -> {v[1]:.3f} {v[2]:+.3f} [{v[3]:+.3f}, {v[4]:+.3f}] {v[5]}/{v[6]}{flag}"
    print(f"[{question}] {label} (n={out['tasks']}, runs {out['runs']})\n    needed tools called {fmt(out['recall'])}\n    completion          {fmt(out['completed'])}")
(Path(sys.argv[1]) / "history.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")

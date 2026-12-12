"""Per-arm call stats for base vs 5,000-tool runs: look-alike calls, unrequested writes, skill reads."""
import json, statistics, sys
from pathlib import Path
R = Path("evaluations/knowledge-graph-search/runs")
base = json.loads(Path("tests/fixtures/brain_eval/corpus-enterprise.json").read_text(encoding="utf-8"))
padded = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
real = {s["name"] for s in base["servers"]}
copy_of = {}
for s in padded["servers"]:
    if s.get("padding"):
        for r in real:
            if s["name"].startswith(r + "-"):
                copy_of[s["name"]] = r
WRITE_KEYS = ()
writes = {f"{s['name']}/{t['name']}" for s in padded["servers"] for t in s["tools"] if t.get("read_only") is False}
def stats(prefix):
    rows = []
    for n in (1, 2, 3):
        rows += json.loads((R / f"{prefix}-{n}/tasks.json").read_text(encoding="utf-8"))["tasks"]
    calls = [c for t in rows for c in t["called"]]
    look = [c for c in calls if c.split("/", 1)[0] in copy_of]
    filler = [c for c in calls if c.split("/", 1)[0].startswith("pad-")]
    tasks_look = [t for t in rows if any(c.split("/", 1)[0] in copy_of for c in t["called"])]
    unreq = sum(len([c for c in set(t["called"]) if c in writes and c not in t["expected_tools"]]) for t in rows)
    m = lambda xs: round(statistics.mean(xs), 2) if xs else None
    return (f"{prefix.split('2026-12-11-')[1]:28} runs {len(rows)} completed {m([t['completed'] for t in rows])} "
            f"| calls/task {m([len(t['called']) for t in rows])} steps {m([t['steps'] for t in rows])} "
            f"| look-alike calls {len(look)} ({len(look)/max(1,len(calls)):.0%}), tasks with one {len(tasks_look)} "
            f"(completed {m([t['completed'] for t in tasks_look])}), filler calls {len(filler)} "
            f"| unrequested writes {unreq} | skill reads {sum(1 for t in rows if t.get('skills_read'))} "
            f"| missing/task {m([len(t['missing']) for t in rows])}")
for p in ["plain-arm-a", "scale-5000-arm-a", "skill-links-arm-b", "scale-5000-arm-b", "skill-links-arm-c", "scale-5000-arm-c", "skill-links-arm-cl", "scale-5000-arm-cl"]:
    print(stats(f"2026-12-11-{p}"))
print("write tools known:", len(writes))

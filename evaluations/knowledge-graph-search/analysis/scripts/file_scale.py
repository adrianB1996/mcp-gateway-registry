"""File the 5,000-tool look-alike scale runs: fix paths, fill run pages, comparisons, README rows."""
import re, sys
from pathlib import Path
S = Path(sys.argv[1])
R = Path("evaluations/knowledge-graph-search/runs")
FIND = "../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete"
PLACEHOLDER = "Written by run_baseline.py. Replace this line with what the run tests and why."
LOCAL = re.compile(r"'C:\\Users\\[^']*\\corpus-enterprise-lookalike-5000\.json'")
PORTABLE = "/tmp/brain-eval/corpus-enterprise-lookalike-5000.json"
CORPUS = ("The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` "
          "(SHA-256 `4ecececb3f44...`): 2,386 tools on scoped copies of the 28 record servers, the rest filler. "
          "The registry's security scan switched off 265 of the 608 padding servers (253 filler, 12 `audiencelab` copies) on YARA matches for export and download tools, false positives on the eval's canned fake servers. "
          "This was not overridden, so the registry showed 2,886 tools, including 2,290 of the 2,386 look-alike tools.")
ARMS = {"b": ("B", "brain off"), "c": ("C", "personal memory on"), "cl": ("C+links", "personal memory and skill step tools on")}
BASE = {"b": "skill-links-arm-b", "c": "skill-links-arm-c", "cl": "skill-links-arm-cl"}
VERDICT = f"The verdict is in [finding 65]({FIND})."

def page(name):
    return R / f"2026-12-11-{name}" / "run.md"

def fill(name, text):
    p = page(name); t = p.read_bytes().decode("utf-8")
    t = LOCAL.sub(PORTABLE, t)
    if PLACEHOLDER in t:
        t = t.replace(PLACEHOLDER, text + "\n\n" + VERDICT)
    assert "C:\\Users\\" not in t, name
    p.write_bytes(t.encode("utf-8"))

fill("scale-retrieval-base", "Search before padding, for the look-alike scale test: arm B retrieval on the enterprise corpus as registered, brain off, no tasks. The paired baseline for [scale-retrieval-5000](../2026-12-11-scale-retrieval-5000/run.md).")
fill("scale-retrieval-5000", "Search after padding: the same 283 queries as [scale-retrieval-base](../2026-12-11-scale-retrieval-base/run.md), arm B, brain off, no tasks. " + CORPUS)
for arm, (label, desc) in ARMS.items():
    for n in (1, 2, 3):
        fill(f"scale-5000-arm-{arm}-{n}",
             f"Look-alike scale test, arm {label}: {desc}. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, gateway client, on the padded registry. "
             + CORPUS + f" The arms B, C and C+links were run in turn, three passes; this is run {n}. "
             f"It pairs with [{BASE[arm]}-{n}](../2026-12-11-{BASE[arm]}-{n}/run.md), the same arm on the unpadded corpus the same day. "
             "The batch was paused once for about 70 minutes between runs (C-3 was restarted from the beginning); the padding stayed registered.")

# Comparisons on the last run page
blocks = re.split(r"^=== ", (S / "scale_compare.txt").read_text(encoding="utf-8"), flags=re.M)
tables = {}
for b in blocks:
    if not b.strip(): continue
    head, body = b.split("\n", 1)
    if head.endswith(" completed") and "clean" not in head:
        body = "\n".join(l for l in body.splitlines() if not l.startswith("WARNING")).strip()
        tables[head.rsplit(" ", 1)[0]] = body
TITLES = {
    "scale B vs C": "B (baseline) against C, at 5,000 tools",
    "scale C vs C+links": "C (baseline) against C+links, at 5,000 tools",
    "scale B vs C+links": "B (baseline) against C+links, at 5,000 tools",
    "B base vs scale": "B unpadded (baseline) against B at 5,000 tools",
    "C base vs scale": "C unpadded (baseline) against C at 5,000 tools",
    "C+links base vs scale": "C+links unpadded (baseline) against C+links at 5,000 tools",
}
sec = ["### Comparisons across the batch", "",
       "Each task's score is its mean over the arm's three runs (`compare_runs.py ... --also-a ... --also-b ...`). Clean completion gives the same tables: no completed task made an unrequested write. The unpadded runs are the same day's `skill-links-arm-*` runs; `compare_runs.py` warns that the corpus files differ, which is the point of the comparison.", ""]
for key, title in TITLES.items():
    sec += [f"#### {title}, completion, three runs per arm", "", "```text", tables[key], "```", ""]
p = page("scale-5000-arm-cl-3"); t = p.read_bytes().decode("utf-8")
if "### Comparisons across the batch" not in t:
    t = t.rstrip("\n") + "\n\n" + "\n".join(sec).rstrip("\n") + "\n"
    p.write_bytes(t.encode("utf-8"))

# README rows
readme = Path("evaluations/knowledge-graph-search/README.md"); t = readme.read_bytes().decode("utf-8")
anchor_line = next(l for l in t.splitlines() if "[skill-links-arm-cl-3]" in l)
rows = ["| 2026-12-11 | [scale-retrieval-base](runs/2026-12-11-scale-retrieval-base/run.md) | Retrieval, enterprise corpus, baseline for the look-alike scale test | none | NDCG@10 0.964, top-1 0.92 over 283 queries. Finding 65 |",
        "| 2026-12-11 | [scale-retrieval-5000](runs/2026-12-11-scale-retrieval-5000/run.md) | Retrieval, enterprise corpus padded with look-alike copies to 5,006 tools (2,886 visible) | none | NDCG@10 0.886 (-0.078), top-1 0.78; most misses rank a copy of the right tool first. Finding 65 |"]
for arm, (label, desc) in ARMS.items():
    for n in (1, 2, 3):
        d = R / f"2026-12-11-scale-5000-arm-{arm}-{n}"
        import json
        tasks = json.loads((d / "tasks.json").read_text(encoding="utf-8"))["tasks"]
        comp = sum(x["completed"] for x in tasks) / len(tasks)
        w = re.search(r"(\d+) unrequested writes in (\d+) task runs", (d / "run.md").read_text(encoding="utf-8"))
        rows.append(f"| 2026-12-11 | [scale-5000-arm-{arm}-{n}](runs/2026-12-11-scale-5000-arm-{arm}-{n}/run.md) | Look-alike scale, learning curve, enterprise corpus padded to 5,006 tools (2,886 visible), step limit 60, {desc}, gateway client | `gemma4:12b` | Completion {comp:.2f}; {w.group(1)} unrequested writes in {w.group(2)} task runs. Finding 65 |")
if "[scale-retrieval-5000]" not in t:
    t = t.replace(anchor_line, anchor_line + "\n" + "\n".join(rows), 1)
    readme.write_bytes(t.encode("utf-8"))
print("done")

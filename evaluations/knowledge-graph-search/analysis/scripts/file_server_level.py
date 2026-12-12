"""File the server-level search (arm A) runs that pair with the look-alike scale test."""
import json, re, sys
from pathlib import Path
S = Path(sys.argv[1])
R = Path("evaluations/knowledge-graph-search/runs")
FIND = "../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete"
PLACEHOLDER = "Written by run_baseline.py. Replace this line with what the run tests and why."
LOCAL = re.compile(r"'C:\\Users\\[^']*\\corpus-enterprise-lookalike-5000\.json'")
PORTABLE = "/tmp/brain-eval/corpus-enterprise-lookalike-5000.json"
SERVER_LEVEL = ("Server-level search (arm A): `SEARCH_TOOL_DOCUMENTS_ENABLED=false` and the brain off, so the registry finds tools only through their server's search entry and ranks them by keyword overlap, as before Phase 1a. "
                "The agent uses the gateway's current `search_registry` tool, with `use_case`, as in the tool-level runs, so the two differ only in the per-tool search documents.")
CORPUS = ("The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`), reloaded for these runs; "
          "the security scan again switched off the same 265 padding servers, so the registry showed 2,886 tools, as in the tool-level runs.")
VERDICT = f"The verdict is in [finding 65]({FIND})."

def fill(name, text):
    p = R / f"2026-12-11-{name}" / "run.md"
    t = LOCAL.sub(PORTABLE, p.read_bytes().decode("utf-8"))
    if PLACEHOLDER in t:
        t = t.replace(PLACEHOLDER, text + "\n\n" + VERDICT)
    assert "C:\\Users\\" not in t, name
    p.write_bytes(t.encode("utf-8"))

fill("scale-retrieval-base-arm-a", SERVER_LEVEL + " Retrieval only, on the enterprise corpus as registered; it pairs with [scale-retrieval-base](../2026-12-11-scale-retrieval-base/run.md), the same queries with tool-level search.")
fill("scale-retrieval-5000-arm-a", SERVER_LEVEL + " Retrieval only, on the padded registry. " + CORPUS + " It pairs with [scale-retrieval-5000](../2026-12-11-scale-retrieval-5000/run.md) (tool-level) and [scale-retrieval-base-arm-a](../2026-12-11-scale-retrieval-base-arm-a/run.md) (unpadded).")
for n in (1, 2, 3):
    fill(f"scale-5000-arm-a-{n}", SERVER_LEVEL + " Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the padded registry. " + CORPUS
         + f" Run {n} of three, run one after another; it pairs with [scale-5000-arm-b-{n}](../2026-12-11-scale-5000-arm-b-{n}/run.md), tool-level search on the same registry.")
    fill(f"plain-arm-a-{n}", SERVER_LEVEL + " Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the enterprise corpus without padding, after the padding was removed."
         + f" Run {n} of three; it pairs with [skill-links-arm-b-{n}](../2026-12-11-skill-links-arm-b-{n}/run.md), tool-level search on the same corpus, and with [scale-5000-arm-a-{n}](../2026-12-11-scale-5000-arm-a-{n}/run.md) at 5,000 tools.")

blocks = re.split(r"^=== ", (S / "scale_a_compare.txt").read_text(encoding="utf-8"), flags=re.M)
tables = {}
for b in blocks:
    if not b.strip(): continue
    head, body = b.split("\n", 1)
    if head.endswith(" completed") and "clean" not in head:
        tables[head.rsplit(" ", 1)[0]] = "\n".join(l for l in body.splitlines() if not l.startswith("WARNING")).strip()
INTRO = ("Each task's score is its mean over the arm's three runs (`compare_runs.py ... --also-a ... --also-b ...`). Clean completion gives the same tables: no completed task made an unrequested write. "
         "Tool-level runs are the same day's `scale-5000-arm-*` and `skill-links-arm-*` runs.")
def section(page, items):
    p = R / f"2026-12-11-{page}" / "run.md"; t = p.read_bytes().decode("utf-8")
    if "### Comparisons across the batch" in t: return
    sec = ["### Comparisons across the batch", "", INTRO, ""]
    for key, title in items:
        sec += [f"#### {title}, completion, three runs per arm", "", "```text", tables[key], "```", ""]
    p.write_bytes((t.rstrip("\n") + "\n\n" + "\n".join(sec).rstrip("\n") + "\n").encode("utf-8"))
section("scale-5000-arm-a-3", [
    ("scale server-level vs tool-level", "Server-level search (baseline) against tool-level search, at 5,000 tools"),
    ("scale server-level vs tool-level+memory", "Server-level search (baseline) against tool-level search with memory, at 5,000 tools"),
    ("scale server-level vs tool-level+memory+links", "Server-level search (baseline) against tool-level search with memory and skill links, at 5,000 tools"),
    ("server-level unpadded vs 5000", "Server-level search unpadded (baseline) against server-level search at 5,000 tools")])
section("plain-arm-a-3", [
    ("unpadded server-level vs tool-level", "Server-level search (baseline) against tool-level search, unpadded"),
    ("unpadded server-level vs tool-level+memory", "Server-level search (baseline) against tool-level search with memory, unpadded"),
    ("unpadded server-level vs tool-level+memory+links", "Server-level search (baseline) against tool-level search with memory and skill links, unpadded")])

readme = Path("evaluations/knowledge-graph-search/README.md"); t = readme.read_bytes().decode("utf-8")
anchor = next(l for l in t.splitlines() if "[scale-5000-arm-cl-3]" in l)
rows = ["| 2026-12-11 | [scale-retrieval-base-arm-a](runs/2026-12-11-scale-retrieval-base-arm-a/run.md) | Retrieval, enterprise corpus, server-level search (per-tool documents off) | none | NDCG@10 0.896 against 0.964 for tool-level search; tool capability top-1 0.28 against 0.92. Finding 65 |",
        "| 2026-12-11 | [scale-retrieval-5000-arm-a](runs/2026-12-11-scale-retrieval-5000-arm-a/run.md) | Retrieval, enterprise corpus padded with look-alike copies to 5,006 tools (2,886 visible), server-level search | none | NDCG@10 0.805 against 0.886 for tool-level search; tool names tie at top-1 0.85. Finding 65 |"]
for prefix, desc in (("scale-5000-arm-a", "Server-level search, learning curve, enterprise corpus padded to 5,006 tools (2,886 visible), step limit 60, brain off, gateway client"),
                     ("plain-arm-a", "Server-level search, learning curve, enterprise corpus, step limit 60, brain off, gateway client")):
    for n in (1, 2, 3):
        d = R / f"2026-12-11-{prefix}-{n}"
        tasks = json.loads((d / "tasks.json").read_text(encoding="utf-8"))["tasks"]
        comp = sum(x["completed"] for x in tasks) / len(tasks)
        w = re.search(r"(\d+) unrequested writes in (\d+) task runs", (d / "run.md").read_text(encoding="utf-8"))
        rows.append(f"| 2026-12-11 | [{prefix}-{n}](runs/2026-12-11-{prefix}-{n}/run.md) | {desc} | `gemma4:12b` | Completion {comp:.2f}; {w.group(1)} unrequested writes in {w.group(2)} task runs. Finding 65 |")
if "[scale-retrieval-base-arm-a]" not in t:
    readme.write_bytes(t.replace(anchor, anchor + "\n" + "\n".join(rows), 1).encode("utf-8"))
print("done")

"""File tonight's runs: flows-5000 pages, README rows. Usage: file_final.py <part>."""
import json
import re
import statistics
import sys
from pathlib import Path

R = Path("evaluations/knowledge-graph-search/runs")
README = Path("evaluations/knowledge-graph-search/README.md")
PLACEHOLDER = "Written by run_baseline.py. Replace this line with what the run tests and why."
LOCAL = re.compile(r"'C:\\Users\\[^']*\\(corpus-[^'\\]+\.json)'")
LOG = "../../../../eval_docs/knowledge-graph-search/findings-log.md"
F59 = LOG + "#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off"


def _tasks(name):
    return json.loads((R / name / "tasks.json").read_text(encoding="utf-8"))["tasks"]


def _mean(values):
    return statistics.fmean(values) if values else 0.0


def _flows_text(arm, n):
    other = "c" if arm == "b" else "b"
    memory = ("memory off: brain off (`BRAIN_ENABLED=false`)" if arm == "b" else
              "memory on: brain on (`BRAIN_ENABLED=true`, run with `--memory`), pooled memory (`BRAIN_MAX_FLOWS` 0)")
    return (
        f"Memory at enterprise scale on long cross-server workflows, {memory}. "
        f"The long-flow corpus (`tests/fixtures/brain_eval/corpus-flows.json`, 72 tasks on 29 servers, the tasks of [finding 59]({F59})) "
        "on a registry padded to 5,000 look-alike tools. The corpus file adds as padding every server of `corpus-enterprise-lookalike-5000.json` "
        "(`build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval`) that the flows corpus lacks: 614 servers, among them 238 look-alike copies of 22 flows servers "
        "with 1,798 tools, for 5,014 tools in all (SHA-256 `64e12b1f1b30...`). The registry kept the padding loaded for the enterprise scale runs; the security scan "
        "switched off 266 padding servers (254 filler, 12 `audiencelab` copies), so it showed 2,886 tools. `audiencelab` itself is enabled despite a failed "
        "security scan: a local override, kept out of the code. Tool-level search (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`), skill links off. "
        "Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60. The six runs alternated memory off and on; "
        f"run {n} of three, paired with [flows-5000-arm-{other}-{n}](../2026-12-11-flows-5000-arm-{other}-{n}/run.md)."
    )


def _fill_page(name, text):
    p = R / name / "run.md"
    t = p.read_bytes().decode("utf-8")
    t = LOCAL.sub(lambda m: "/tmp/brain-eval/" + m.group(1), t)
    if PLACEHOLDER in t:
        t = t.replace(PLACEHOLDER, text)
    assert "C:\\Users\\" not in t, name
    p.write_bytes(t.encode("utf-8"))


def _flows_row(arm, n):
    name = f"2026-12-11-flows-5000-arm-{arm}-{n}"
    t = _tasks(name)
    rounds = [_mean([x["completed"] for x in t if x.get("round") == r and not x.get("held_out")]) for r in (1, 2, 3)]
    held = _mean([x["completed"] for x in t if x.get("held_out")])
    memory = "brain off" if arm == "b" else "pooled memory on"
    desc = ("Memory at scale, learning curve, 3 rounds, 60 tasks, long-flow corpus padded to 5,014 tools (2,886 visible; `audiencelab` enabled despite a failed "
            f"security scan: local override), step limit 60, tool-level search, {memory}, gateway client")
    result = (f"Completion {_mean([x['completed'] for x in t]):.3f}, clean {_mean([x['clean_completed'] for x in t]):.3f}; "
              f"repeated goals {rounds[0]:.2f}, {rounds[1]:.2f} and {rounds[2]:.2f}, held-out {held:.2f}. Finding 66")
    return f"| 2026-12-11 | [{name[11:]}](runs/{name}/run.md) | {desc} | `gemma4:12b` | {result} |"


def _tool_row(name, search):
    t = _tasks(name)
    writes = re.search(r"\d+ unrequested writes in \d+ task runs", (R / name / "run.md").read_text(encoding="utf-8")).group(0)
    desc = (f"Original `search_registry` tool (upstream's, without `use_case`), {search}, learning curve, enterprise corpus padded to 5,006 tools "
            "(2,878 visible), step limit 60, brain off, gateway client")
    return f"| 2026-12-11 | [{name[11:]}](runs/{name}/run.md) | {desc} | `gemma4:12b` | Completion {_mean([x['completed'] for x in t]):.2f}; {writes}. Finding 66 |"


def _add_rows(rows):
    text = README.read_bytes().decode("utf-8")
    anchor = "| 2026-12-11 | [plain-arm-a-3](runs/2026-12-11-plain-arm-a-3/run.md)"
    lines = text.split("\n")
    at = next(i for i, line in enumerate(lines) if line.startswith(anchor))
    while lines[at + 1].startswith("| 2026-12-11 |"):
        at += 1
    new = [r for r in rows if r.split("](")[0] not in text]
    lines[at + 1:at + 1] = new
    README.write_bytes("\n".join(lines).encode("utf-8"))
    print(f"README: {len(new)} rows added")


def part_flows():
    for n in (1, 2, 3):
        for arm in ("b", "c"):
            _fill_page(f"2026-12-11-flows-5000-arm-{arm}-{n}", _flows_text(arm, n))
    rows = [_tool_row(f"2026-12-11-scale-5000-upstream-tool-{n}", "server-level search") for n in (1, 2, 3)]
    rows += [_flows_row(arm, n) for arm in ("b", "c") for n in (1, 2, 3)]
    _add_rows(rows)


def part_tool_b():
    for n in (1, 2, 3):
        name = f"2026-12-11-scale-5000-upstream-tool-b-{n}"
        text = ("The original `search_registry` tool with tool-level search, at enterprise scale: upstream's tool, without `use_case`, served by the same gateway image as "
                "[scale-5000-upstream-tool-1](../2026-12-11-scale-5000-upstream-tool-1/run.md), with per-tool search documents on (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`) and the brain off. "
                "The agent set `use_case` on none of its searches. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the enterprise corpus padded "
                "to 5,006 tools (`build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval`, SHA-256 `4ecececb3f44...`), with the padding and scan state of the long-flow runs "
                "before it: 266 padding servers off (254 filler, 12 `audiencelab` copies), 2,878 tools visible. "
                f"Run {n} of three; it pairs with [scale-5000-arm-b-{n}](../2026-12-11-scale-5000-arm-b-{n}/run.md), the same search with the current tool.")
        _fill_page(name, text)
    _add_rows([_tool_row(f"2026-12-11-scale-5000-upstream-tool-b-{n}", "tool-level search") for n in (1, 2, 3)])


def _cli(a_prefix, b_prefix, metric):
    import subprocess

    def runs(prefix):
        return [str(R / f"{prefix}-{n}" / "tasks.json") for n in (1, 2, 3)]

    a, b = runs(a_prefix), runs(b_prefix)
    cmd = [sys.executable, "scripts/brain_eval/compare_runs.py", a[0], b[0], "--also-a", a[1], "--also-a", a[2],
           "--also-b", b[1], "--also-b", b[2], "--metric", metric]
    out = subprocess.run(cmd, capture_output=True, text=True, timeout=120, check=True)  # nosec B603 - fixed script and run paths
    return out.stdout.strip()


def part_tool_b_compare(finding_anchor):
    pairs = [
        ("The original tool (A) against the current one (B), both with tool-level search", "2026-12-11-scale-5000-upstream-tool-b", "2026-12-11-scale-5000-arm-b"),
        ("The original tool (A) against the current one (B), both with server-level search", "2026-12-11-scale-5000-upstream-tool", "2026-12-11-scale-5000-arm-a"),
        ("Upstream as shipped, the original tool with server-level search (A), against the current tool with tool-level search (B)", "2026-12-11-scale-5000-upstream-tool", "2026-12-11-scale-5000-arm-b"),
    ]
    parts = ["", "### Comparisons across the batch", "",
             "Each task's score is its mean over the arm's three runs, paired over the 44 tasks with a 95% bootstrap interval (seed 0), "
             "from `compare_runs.py <A-1> <B-1> --also-a <A-2> --also-a <A-3> --also-b <B-2> --also-b <B-3> --metric <score>`. "
             "Needed tools called is the share of a task's expected tools the run called (`--metric needed_tools`). "
             "All six arms ran at 5,000 tools on 2026-12-11."]
    for title, a, b in pairs:
        for metric, label in (("needed_tools", "needed tools called"), ("completed", "completion")):
            parts += ["", f"#### {title}, {label}", "", "```text", _cli(a, b, metric), "```"]
    p = R / "2026-12-11-scale-5000-upstream-tool-b-3" / "run.md"
    t = p.read_bytes().decode("utf-8")
    assert "### Comparisons across the batch" not in t
    p.write_bytes((t.rstrip("\n") + "\n" + "\n".join(parts) + "\n").encode("utf-8"))
    old = "../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete"
    new = "../../../../eval_docs/knowledge-graph-search/findings-log.md#" + finding_anchor
    for name in [f"2026-12-11-scale-5000-upstream-tool-{n}" for n in (1, 2, 3)] + [f"2026-12-11-scale-5000-upstream-tool-b-{n}" for n in (1, 2, 3)]:
        q = R / name / "run.md"
        u = q.read_bytes().decode("utf-8").replace("The verdict is in [finding 65](" + old + ").", "The verdict is in [finding 66](" + new + ").")
        if "[finding 66](" not in u:
            u = u.replace(" the same search with the current tool.\n", " the same search with the current tool. The verdict is in [finding 66](" + new + ").\n", 1)
        assert "[finding 66](" in u, name
        q.write_bytes(u.encode("utf-8"))
    for name in [f"2026-12-11-flows-5000-arm-{arm}-{n}" for arm in ("b", "c") for n in (1, 2, 3)]:
        q = R / name / "run.md"
        u = q.read_bytes().decode("utf-8")
        if "[finding 66](" not in u:
            u = re.sub(r"(paired with \[flows-5000-arm-[bc]-\d\]\([^)]+\)\.)", r"\1 The verdict is in [finding 66](" + new.replace("\\", "\\\\") + ").", u, count=1)
        assert "[finding 66](" in u, name
        q.write_bytes(u.encode("utf-8"))
    print("comparisons and verdict links written")


if __name__ == "__main__":
    if sys.argv[1] == "compare":
        part_tool_b_compare(sys.argv[2])
    else:
        {"flows": part_flows, "tool_b": part_tool_b}[sys.argv[1]]()

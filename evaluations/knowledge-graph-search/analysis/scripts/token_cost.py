"""What the whole-task eval runs would cost on the Claude API, from the filed run records.

Token counts in the records come from Gemma's tokenizer (Ollama). Claude counts the same text
differently, so a TOKENIZER factor scales input and visible output. Thinking is not in the
records; THINK_PER_CALL output tokens a model call is added for models that think.
"""
import json
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from token_use import RUNS, _output_estimate, _records, _task_files  # noqa: E402

TOKENIZER = 1.3
THINK_PER_CALL = 300
PRICES = {  # $ per million tokens: input, 5m cache write, cache read, output (platform.claude.com pricing, 2026-12-12)
    "Claude Haiku 5.5": (0.10, 0.125, 0.01, 0.50),
    "Claude Sonnet 5.5": (2.00, 2.50, 0.10, 10.00),
    "Claude Opus 5.5": (4.00, 5.00, 0.20, 20.00),
    "Claude Fable 5.2": (8.00, 10.00, 0.20, 40.00),
}

tasks = []
for folder in sorted(p for p in RUNS.iterdir() if p.is_dir()):
    for f in _task_files(folder):
        meta, recs = _records(f)
        for t in recs:
            tasks.append({
                "run": folder.name, "model": meta.get("model"), "corpus": meta.get("corpus_sha256"),
                "steps": int(t.get("steps") or 0), "prompt": t.get("prompt_tokens") or 0,
                "max": t.get("max_prompt_tokens") or 0, "out": _output_estimate(t),
            })

measured = [t for t in tasks if t["prompt"] > 0 and t["steps"] > 0]
per_call = defaultdict(lambda: [0, 0])
for t in measured:
    per_call[t["corpus"]][0] += t["prompt"]; per_call[t["corpus"]][1] += t["steps"]
overall_call = sum(v[0] for v in per_call.values()) / sum(v[1] for v in per_call.values())
final_ratio = statistics.mean(t["max"] / (t["prompt"] / t["steps"]) for t in measured)
imputed = 0
for t in tasks:
    if t["prompt"] > 0 or t["steps"] == 0:
        continue
    pc = per_call[t["corpus"]]
    avg = pc[0] / pc[1] if pc[1] else overall_call
    t["prompt"] = avg * t["steps"]; t["max"] = min(t["prompt"], avg * final_ratio); imputed += 1

# Shared prefix per run (tools + system prompt): smallest first-call prompt seen in the run.
first = defaultdict(list)
for t in measured:
    if t["steps"] == 1:
        first[t["run"]].append(t["prompt"])
    elif t["steps"] == 2:
        first[t["run"]].append(t["prompt"] - t["max"])
shared = {run: min(v) for run, v in first.items()}

def _totals(selected):
    tot = defaultdict(float)
    runs = set()
    for t in selected:
        s = min(shared.get(t["run"], 0), t["max"])
        tot["input"] += t["prompt"]; tot["write"] += t["max"] - s; tot["read"] += t["prompt"] - t["max"] + s
        tot["out"] += t["out"]; tot["calls"] += t["steps"]; tot["tasks"] += 1
        if t["run"] not in runs:
            runs.add(t["run"]); tot["write"] += s; tot["read"] -= s
    return {k: v * (TOKENIZER if k in ("input", "write", "read", "out") else 1) for k, v in tot.items()}

def _cost(tot, price, thinking):
    inp, wr, rd, out = price
    out_tokens = tot["out"] + (THINK_PER_CALL * tot["calls"] if thinking else 0)
    plain = tot["input"] * inp / 1e6 + out_tokens * out / 1e6
    cached = tot["write"] * wr / 1e6 + tot["read"] * rd / 1e6 + out_tokens * out / 1e6
    return plain, cached, out_tokens

def _report(label, selected):
    tot = _totals(selected)
    print(f"\n== {label}: {tot['tasks']:.0f} task runs, {tot['calls']:.0f} model calls")
    print(f"   Claude-scaled tokens (x{TOKENIZER}): input {tot['input']/1e6:.1f} M (cache writes {tot['write']/1e6:.1f} M, reads {tot['read']/1e6:.1f} M), visible output {tot['out']/1e6:.2f} M, thinking at {THINK_PER_CALL}/call {THINK_PER_CALL*tot['calls']/1e6:.1f} M")
    for name, price in PRICES.items():
        for thinking in (False, True):
            if name in ("Claude Opus 5.5", "Claude Fable 5.2") and not thinking:
                continue
            plain, cached, _ = _cost(tot, price, thinking)
            tag = "thinking" if thinking else "no thinking"
            print(f"   {name:18s} {tag:11s}  no cache ${plain:>9,.2f}   cached ${cached:>9,.2f}")

print(f"tasks: {len(tasks)}, measured: {len(measured)}, imputed from per-call averages: {imputed}")
print(f"overall input per model call {overall_call:,.0f} Gemma tokens; final prompt / mean prompt {final_ratio:.2f}")
print(f"largest prompt in any task: {max(t['max'] for t in tasks):,.0f} Gemma tokens; tasks over 100k: {sum(1 for t in tasks if t['max'] > 100_000)}")
print(f"shared prefix found for {len(shared)} runs; median {statistics.median(shared.values()):,.0f} Gemma tokens")
_report("All whole-task runs so far", tasks)
_report("Measured runs only (gemma4:12b)", measured)
recent = [t for t in tasks if t["run"].startswith("2026-12-11-scale-5000")]
_report("2026-12-11 runs at 5,000 tools", recent)
per_run = defaultdict(list)
for t in recent:
    per_run[t["run"]].append(t)
print(f"   ({len(per_run)} run folders; tasks per folder {sorted({len(v) for v in per_run.values()})})")

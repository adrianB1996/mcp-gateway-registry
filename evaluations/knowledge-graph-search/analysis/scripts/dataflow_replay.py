"""Data-flow links: tool A's output field feeds tool B's input. Static coverage of the flow goals, then a replay
of the long-flow runs: which of the agent's missed tools the links would have suggested, at what cost, against memory."""
import json
import re
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

R = Path("evaluations/knowledge-graph-search/runs")
corpus = json.loads(Path("tests/fixtures/brain_eval/corpus-flows.json").read_text(encoding="utf-8"))
tools = {t["id"]: t for s in corpus["servers"] for t in s["tools"]}
MAX_SHARED = 10
LIMIT = 3


def norm(name, loose):
    n = name.lower()
    if not loose:
        return n
    n = re.sub(r"_ids$", "_id", n)
    n = re.sub(r"ies$", "y", n)
    n = re.sub(r"(?<!s)s$", "", n)
    return n


def build(loose):
    params = {tid: {norm(p, loose) for p in (t.get("input_schema") or {}).get("properties", {})} for tid, t in tools.items()}
    outs = {tid: {norm(f, loose) for f in (t.get("returns") or {})} for tid, t in tools.items()}
    use = Counter(p for ps in params.values() for p in ps)
    common = {p for p, n in use.items() if n > MAX_SHARED}
    links = defaultdict(dict)
    for a, fields in outs.items():
        fields = fields - common
        if not fields:
            continue
        for b, ps in params.items():
            if a != b and fields & ps:
                links[a][b] = len(fields & ps) / max(1, sum(use[p] for p in fields & ps))
    return links, common


def static(links):
    goals = {}
    for t in corpus["tasks"]:
        if t["domain"] == "flows":
            goals[t["goal_id"]] = t["expected_tools"]
    pairs = linked_pair = reach = steps = 0
    for exp in goals.values():
        for i in range(1, len(exp)):
            pairs += 1
            linked_pair += exp[i] in links.get(exp[i - 1], {})
            steps += 1
            reach += any(exp[i] in links.get(e, {}) for e in exp[:i])
    deg = [len(v) for v in links.values()]
    return len(goals), pairs, linked_pair, steps, reach, deg


def suggest(seeds, links):
    scores = defaultdict(float)
    for s in seeds:
        for n, w in links.get(s, {}).items():
            if n not in seeds:
                scores[n] += w
    return sorted(scores, key=lambda x: (-scores[x], x))[: LIMIT * max(1, len(seeds))]


def load(pattern):
    rows = []
    for n in (1, 2, 3):
        p = R / pattern.format(n=n) / "tasks.json"
        rows += json.loads(p.read_text(encoding="utf-8"))["tasks"]
    return rows


def offered(t):
    s = set()
    for d in t.get("search_details") or []:
        s.update(d.get("added") or [])
    return s


for loose in (False, True):
    links, common = build(loose)
    g, pairs, lp, steps, reach, deg = static(links)
    print(f"\n=== {'normalised' if loose else 'exact'} names; common names left out: {sorted(common)[:12]}")
    print(f"tools with outgoing links {len(links)}/{len(tools)}, out-degree median {st.median(deg) if deg else 0}, max {max(deg) if deg else 0}")
    print(f"flow goals {g}: consecutive steps linked {lp}/{pairs}; later steps reachable from an earlier step {reach}/{steps}")
    for label, pattern, filt in (
        ("brain off, all rounds", "2026-12-10-flows-sentence-arm-b-{n}", lambda t: True),
        ("brain off, held-out", "2026-12-10-flows-sentence-arm-b-{n}", lambda t: t["held_out"]),
        ("memory, round 3 repeated", "2026-12-10-flows-sentence-arm-c-{n}", lambda t: t["round"] == 3 and not t["held_out"]),
        ("memory, held-out", "2026-12-10-flows-sentence-arm-c-{n}", lambda t: t["held_out"]),
    ):
        rows = [t for t in load(pattern) if filt(t)]
        missed = rescued = added = added_needed = mem_rescued = mem_added = 0
        for t in rows:
            exp = set(t["expected_tools"]); called = [c for c in t["called"] if c in tools]
            miss = exp - set(t["called"])
            sug = set(suggest(list(dict.fromkeys(called)), links))
            off = offered(t)
            missed += len(miss); rescued += len(miss & sug); added += len(sug); added_needed += len(sug & exp)
            mem_rescued += len(miss & off); mem_added += len(off)
        print(f"  {label}: tasks {len(rows)}, missed tools {missed}; data-flow suggests {added} ({added/len(rows):.1f}/task), "
              f"{added_needed} needed, {rescued} of the missed; memory offered {mem_added}, {mem_rescued} of the missed")

links, _ = build(True)
print("\nheld-out rescues, brain off:")
for t in load("2026-12-10-flows-sentence-arm-b-{n}"):
    if not t["held_out"]:
        continue
    miss = set(t["expected_tools"]) - set(t["called"])
    called = list(dict.fromkeys(c for c in t["called"] if c in tools))
    sug = suggest(called, links)
    hit = miss & set(sug)
    if hit:
        src = {h: [c for c in called if h in links.get(c, {})] for h in hit}
        print(f"  {t['goal_id']}: {src}; also suggested {sorted(set(sug) - hit)}")

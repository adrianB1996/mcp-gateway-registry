# 2026-12-06-use-case-replay

## What and why

[Finding 46](../../../../eval_docs/knowledge-graph-search/findings-log.md#46-even-perfect-outcome-feedback-does-not-lift-memory-past-the-bar) found that what memory gets wrong comes from its key: it matches a new search to the caller's past searches by their short query text, so the caller's other goals match too. The proposal is an optional `use_case` on the search tool: unless the user asked for a specific tool, the agent sets it to a summary of what the user is trying to do, and memory matches on that. Memory today is also purely semantic. This replay asks, without agent runs, which key and which matching would make memory recall the right tools.

It replays the three arm B learning-curve runs (brain off, so what the agent called owes nothing to memory). For each run and caller, memory holds the earlier rounds' tasks: their key texts and the tools the task called. Each later task looks memory up and gets the tools of past tasks that match well enough, at most 8, most often seen first.

- Keys: `query`, the task's search queries, one lookup each (memory today); `request`, the user's request as the task states it; `summary`, one sentence `gemma4:12b` wrote from the request when asked for the search's `use_case` (prompt in `summaries.json`).
- Matching: `semantic` (cosine of the registry's `all-MiniLM-L6-v2` embeddings), `lexical` (TF-IDF cosine over words and ids) and `hybrid` (their mean).
- Memory: `all` past tasks, or only `clean` ones (the ceiling of finding 46).

Each variant's threshold is the one with the best F1 of precision and coverage on round 2 (memory from round 1); round 3 (memory from rounds 1 and 2) is reported. Measures, per task: precision (share of added tools the task expected), coverage (share of expected tools added), wrong additions, and rescued (share of the expected tools the agent missed in the replayed run that memory added: the part that could raise completion). Round 3 has 183 repeated and 63 held-out lookups over the three runs, with 100 and 29 missed tools.

Two simplifications apply to every key alike: a past task's tools are all the tools it called, not those the chain rule links to each search, and the summaries come from the request alone, where a real agent may add context. The query key at the registry's 0.5 threshold gives precision 0.46, close to the 0.43 arm C's live round 3 showed (finding 45), so the replay tracks live memory.

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` with `use_case_replay.py` uncommitted |
| Runs replayed | [lc-arm-b-1](../2026-12-05-lc-arm-b-1/run.md), [-2](../2026-12-05-lc-arm-b-2/run.md), [-3](../2026-12-05-lc-arm-b-3/run.md) |
| Summaries | `gemma4:12b`, temperature 0, 190 distinct requests, 61 s |
| Embeddings | `/app/registry/models/all-MiniLM-L6-v2` in `brain-eval-registry`, 673 distinct key texts |
| Files | `summaries.json`, `texts.json`, `embed.py`, `result.json` (every variant, its threshold grid and its round 3 tasks). `vectors.json` (5.7 MB) is not committed; the embed step rebuilds it |

```bash
B="runs/2026-12-05-lc-arm-b-1/tasks.json runs/2026-12-05-lc-arm-b-2/tasks.json runs/2026-12-05-lc-arm-b-3/tasks.json"
uv run python scripts/brain_eval/use_case_replay.py summaries $B --output summaries.json
uv run python scripts/brain_eval/use_case_replay.py texts $B --summaries summaries.json --output texts.json
MSYS_NO_PATHCONV=1 docker exec -i brain-eval-registry-1 /app/.venv/bin/python -c "$(cat embed.py)" < texts.json > vectors.json
uv run python scripts/brain_eval/use_case_replay.py score $B --summaries summaries.json --texts texts.json --vectors vectors.json --output result.json
```

## Results

Round 3, at each variant's threshold:

| Key / matching / memory | Threshold | Repeated: precision | Coverage | Rescued | Wrong per task | Held-out: precision | Wrong per task |
|---|---|---|---|---|---|---|---|
| query / semantic / all (today) | 0.50 | 0.46 | 0.62 | 0.51 | 1.07 | 0.11 | 0.92 |
| query / semantic / clean | 0.45 | 0.47 | 0.61 | 0.42 | 0.93 | 0.12 | 0.57 |
| query / lexical / all | 0.25 | 0.50 | 0.62 | 0.59 | 0.99 | 0.08 | 1.11 |
| query / hybrid / all | 0.35 | 0.48 | 0.68 | 0.56 | 1.09 | 0.09 | 1.14 |
| request / semantic / all | 0.40 | 0.41 | 0.59 | 0.51 | 1.42 | 0.10 | 1.32 |
| request / hybrid / all | 0.20 | 0.32 | 0.69 | 0.53 | 2.43 | 0.04 | 2.08 |
| summary / semantic / all | 0.45 | 0.50 | 0.71 | 0.52 | 1.11 | 0.09 | 0.65 |
| summary / semantic / clean | 0.45 | 0.64 | 0.60 | 0.34 | 0.46 | 0.18 | 0.14 |
| summary / lexical / all | 0.20 | 0.60 | 0.59 | 0.38 | 0.60 | 0.00 | 0.19 |
| summary / hybrid / all | 0.30 | 0.58 | 0.78 | 0.52 | 0.89 | 0.07 | 0.43 |
| summary / hybrid / clean | 0.25 | 0.54 | 0.69 | 0.38 | 0.84 | 0.05 | 0.67 |

Every variant is in `result.json`. Paired against today's key (query, semantic, all), per round 3 task:

| Variant | Repeated: coverage | Rescued tools per task | Wrong per task | Held-out: wrong per task |
|---|---|---|---|---|
| summary / hybrid / all | +0.155 (+0.087 to +0.224) | +0.005 (-0.049 to +0.060) | -0.175 (-0.366 to +0.005) | -0.492 (-0.857 to -0.143) |
| summary / semantic / all | +0.089 (+0.016 to +0.161) | +0.005 (-0.060 to +0.066) | +0.049 (-0.153 to +0.251) | -0.270 (-0.603 to +0.032) |
| summary / semantic / clean | -0.026 (-0.105 to +0.054) | -0.093 (-0.169 to -0.022) | -0.607 (-0.836 to -0.383) | -0.778 (-1.175 to -0.413) |
| summary / lexical / all | -0.030 (-0.103 to +0.042) | -0.071 (-0.137 to -0.011) | -0.470 (-0.661 to -0.284) | -0.730 (-1.191 to -0.270) |

The verdict is in [finding 47](../../../../eval_docs/knowledge-graph-search/findings-log.md#47-a-use-case-summary-makes-memory-cleaner-but-rescues-no-more-missed-tools).

### Rerun: two hops, and the faulty goals left out

Every variant now also runs with a second hop: from each recalled tool, the caller's most frequent next tools (at most 2 per tool, seen at least twice, 4 in all). `result.json` holds all 36 variants on every goal; no second hop changes a measure by more than 0.01. `result-faults-removed.json` leaves out the 11 goals [finding 48](../../../../eval_docs/knowledge-graph-search/findings-log.md#48-most-tools-the-agent-never-called-are-the-evals-fault-not-the-agents) traced to test faults (mkt-export, mkt-launch, mkt-segment-size, mkt-unsubscribe, bill-refund-duplicate, it-offboard, legal-dsar, hr-book-leave, hr-reorg-move, legal-attestation-chase, fin-fix-misposting): 159 repeated and 51 held-out lookups in round 3, 58 missed tools.

```bash
uv run python scripts/brain_eval/use_case_replay.py score $B --summaries summaries.json --texts texts.json --vectors vectors.json --exclude-goals mkt-export,mkt-launch,mkt-segment-size,mkt-unsubscribe,bill-refund-duplicate,it-offboard,legal-dsar,hr-book-leave,hr-reorg-move,legal-attestation-chase,fin-fix-misposting --output result-faults-removed.json
```

Faulty goals left out, round 3, one hop:

| Key / matching / memory | Threshold | Repeated: precision | Coverage | Rescued | Wrong per task | Held-out: precision | Wrong per task |
|---|---|---|---|---|---|---|---|
| query / semantic / all (today) | 0.50 | 0.50 | 0.61 | 0.50 | 0.85 | 0.12 | 0.43 |
| query / hybrid / all | 0.35 | 0.52 | 0.67 | 0.59 | 0.90 | 0.08 | 0.72 |
| request / semantic / all | 0.40 | 0.50 | 0.62 | 0.60 | 1.02 | 0.07 | 0.53 |
| request / hybrid / all | 0.20 | 0.40 | 0.74 | 0.69 | 1.82 | 0.03 | 1.43 |
| summary / semantic / all | 0.45 | 0.56 | 0.75 | 0.64 | 0.90 | 0.00 | 0.18 |
| summary / semantic / clean | 0.45 | 0.66 | 0.64 | 0.41 | 0.41 | 0.00 | 0.12 |
| summary / hybrid / all | 0.30 | 0.62 | 0.81 | 0.64 | 0.75 | 0.00 | 0.23 |

Paired against today's key: summary, hybrid, all rescues +0.050 missed tools per task (+0.006 to +0.094), coverage +0.200 (+0.134 to +0.267), wrong additions -0.107 (-0.321 to +0.094), held-out wrong -0.196 (-0.608 to +0.176). The verdict is in [finding 49](../../../../eval_docs/knowledge-graph-search/findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing).

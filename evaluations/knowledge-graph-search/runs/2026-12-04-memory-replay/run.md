# 2026-12-04-memory-replay

## What and why

Phase 2 recalls a caller's past searches whose query vectors are close to the new query's (`BRAIN_MIN_SCORE`) and returns a tool once enough of them led to it (`BRAIN_INFERRED_MIN_OBS`). The design left both to be set on the tuning half. A smoke run of arm C showed why that matters: the agent's queries for one goal were far apart ("Hooli opportunity proposal sent email" against the tuning searches for the same goal scored 0.21), so at 0.75 memory returned nothing.

This replay sets the thresholds without agent runs. It embeds all 529 search queries of [docs-text-arm-b](../2026-12-04-docs-text-arm-b/run.md) with the registry's own model (`all-MiniLM-L6-v2`, inside the registry container), aligns each audited search with its query, and rebuilds the tuning half's memory with the registry's chain rule and a 35-second pause between tasks ([finding 39](../../../../eval_docs/knowledge-graph-search/findings-log.md#39-the-designs-call-attribution-loses-multi-step-goals-a-chain-rule-keeps-them)). Then it runs the registry's own `registry.brain.memory.worked_before` on each task's queries:

- a tuning task gets memory from the other tuning tasks only, which is how the thresholds are chosen;
- a hidden task gets memory from every tuning task, which is how they are reported.

For each task it records whether memory returned anything ("entry"), and whether every expected tool was in what search showed the agent ([graph-link-replay](../2026-12-04-graph-link-replay/run.md)'s views) before and after adding the recalled tools. "Precision" is the share of recalled tools the task expected.

On the tuning split, a held-out task has only one other phrasing of its goal to learn from, which is harder on `BRAIN_INFERRED_MIN_OBS=2` than the hidden split, where two tuning phrasings exist.

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase2-personal-memory` with the brain package and `memory_replay.py` uncommitted |
| Run replayed | docs-text-arm-b: `tasks.json` and its audit timeline (07:44:00 to 10:17:30, caller `service-account-admin-bot`) |
| Embeddings | `/app/registry/models/all-MiniLM-L6-v2` in `brain-eval-registry`, 384 dimensions |
| Files | `texts.json` (the queries), `embed.py`, `memory.json` (every threshold pair and slice). `vectors.json` (4.3 MB) is not committed; the embed step below rebuilds it from the same model |

```bash
uv run python scripts/brain_eval/memory_replay.py texts evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json --output texts.json
MSYS_NO_PATHCONV=1 docker exec -i brain-eval-registry-1 /app/.venv/bin/python -c "$(cat embed.py)" < texts.json > vectors.json
uv run python scripts/brain_eval/memory_replay.py score evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json --texts texts.json --vectors vectors.json --views ../2026-12-04-graph-link-replay/views.json --since 2026-12-04T07:44:00 --until 2026-12-04T10:17:30 --output memory.json
```

## Results

Tasks with every expected tool shown, before and after adding what memory recalls:

| Thresholds | Tuning multi-step (38) | Hidden, seen goal, multi-step (56) | Hidden, seen goal (92) | Hidden, unseen goal (84) | Entry, seen multi-step | Precision, seen multi-step | Tools per task |
|---|---|---|---|---|---|---|---|
| none | 0.684 | 0.750 | 0.815 | 0.738 | | | |
| 0.75, 2 (design default) | 0.684 | 0.750 | 0.815 | 0.738 | 0.07 | 0.67 | 0.1 |
| 0.5, 2 | 0.684 | 0.750 | 0.815 | 0.750 | 0.36 | 0.59 | 0.7 |
| **0.5, 1 (chosen)** | **0.737** | **0.804** | **0.848** | **0.762** | **0.54** | **0.48** | **2.1** |
| 0.4, 1 | 0.737 | 0.821 | 0.859 | 0.786 | 0.73 | 0.37 | 3.6 |

- On the tuning split, 0.5 and 0.4 with one observation tie on visibility; 0.5 has the higher precision (0.44 against 0.30), so it was chosen. Every pair with two observations adds nothing on the tuning split.
- At the chosen thresholds, memory makes every expected tool visible on 3 more of the 56 seen multi-step hidden tasks (14 had a tool missing). With perfect goal matching it was 5 ([finding 38](../../../../eval_docs/knowledge-graph-search/findings-log.md#38-a-metadata-graph-helps-new-goals-a-use-graph-helps-repeated-ones)).
- It also returns something for 45% of unseen-goal tasks, with precision 0.33: tools from other goals that share words.
- Stripping words with digits, emails and capitalised words after the first from each query before embedding left the tuning numbers unchanged, so the brain embeds the query as sent.

Finding: [40](../../../../eval_docs/knowledge-graph-search/findings-log.md#40-agents-queries-for-one-goal-match-weakly-memory-adds-little-visibility).

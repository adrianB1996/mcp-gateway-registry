# 2026-12-08-shared-replay

## What and why

Personal memory helps only flows the same caller ran before ([finding 54](../../../../eval_docs/knowledge-graph-search/findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third)): on a caller's first try at a goal, and on held-out goals, it offers almost nothing. This replay asks, without agent runs, what two additions would offer there: use cases shared across users, as the design's Phase 3 proposes, and skills treated as use cases written in advance. It also retests the second hop, which [finding 55](../../../../eval_docs/knowledge-graph-search/findings-log.md#55-on-long-flows-a-second-hop-still-adds-almost-nothing) found useless on one caller's history, on the pooled history of several.

Each of the six long-flow runs counts as one user. A past task is the use case the agent set on its first search and the tools it called, in order. Matching is the registry's own: the hybrid score of `registry.brain.memory.use_case_scores`, threshold 0.3 (`BRAIN_USE_CASE_MIN_SCORE`), at most 8 tools.

- `personal`: the caller's own earlier rounds, as the registry does today. Its round 2 and 3 coverage (0.68 and 0.83) is close to what memory offered live (0.67 and 0.88), so the replay matches the live system.
- `shared, k+ users`: other users' matching tasks; a tool is offered when tasks of at least k distinct other users led to it, standing in for the design's rule that a shared use case shows only once enough users joined it. For a round 1 target the pool is the other users' rounds 2 and 3, which phrase the same goals differently; none of their use cases is worded like the target's. For a held-out target it is the other users' held-out tasks, and 32 of 36 have a use case worded exactly like the target's, since the agent runs at temperature 0: that slice is a colleague making the same request.
- `skills, score s`: the skill whose description best matches the use case, if it scores at least s, offers its tools.
- `+ second hop`: from each offered tool, the next tools that followed it in the pool, seen at least twice, at most 2 per tool.

Every user ran the same 24 goals, so coverage is a best case for how often colleagues repeat each other's flows.

## Setup

| | |
|---|---|
| Date | 2026-12-08 |
| Code | `feat/brain-phase2-personal-memory` with `shared_replay.py` uncommitted |
| Runs replayed | [flows-arm-b-1](../2026-12-06-flows-arm-b-1/run.md) to [-3](../2026-12-06-flows-arm-b-3/run.md), [flows-arm-c-1](../2026-12-06-flows-arm-c-1/run.md) to [-3](../2026-12-06-flows-arm-c-3/run.md) |
| Embeddings | `/app/registry/models/all-MiniLM-L6-v2` in `brain-eval-registry`, 124 distinct texts (use cases and skill descriptions) |
| Files | `texts.json`, `embed.py`, `result.json`. `vectors.json` is not committed; the embed step rebuilds it |

```bash
R="runs/2026-12-06-flows-arm-b-1/tasks.json ... runs/2026-12-06-flows-arm-c-3/tasks.json"
uv run python scripts/brain_eval/shared_replay.py texts $R --output texts.json
docker exec -i brain-eval-registry-1 /app/.venv/bin/python -c "$(cat embed.py)" < texts.json > vectors.json
uv run python scripts/brain_eval/shared_replay.py score $R --texts texts.json --vectors vectors.json --output result.json
```

## Results

Means per lookup. Coverage: share of the task's tools offered. Full flow: share of lookups offered every tool. Precision: share of offered tools the task needed. Rescued: share of the tools the agent missed in that task that were offered.

| Variant | Slice | Lookups | Coverage | Full flow | Precision | Wrong per task | Rescued |
|---|---|---|---|---|---|---|---|
| personal (today) | round 2 | 108 | 0.68 | 0.35 | 0.69 | 1.40 | 0.60 |
| personal (today) | round 3 | 108 | 0.83 | 0.52 | 0.69 | 1.74 | 0.71 |
| personal (today) | held-out | 36 | 0.11 | 0.00 | 0.20 | 2.00 | 0.00 |
| shared, 1+ users | round 1 | 108 | 0.92 | 0.72 | 0.70 | 1.86 | 0.85 |
| shared, 2+ users | round 1 | 108 | 0.85 | 0.64 | 0.71 | 1.62 | 0.72 |
| shared, 3+ users | round 1 | 108 | 0.83 | 0.51 | 0.73 | 1.42 | 0.68 |
| shared, 3+ users, + second hop | round 1 | 108 | 0.89 | 0.72 | 0.58 | 3.03 | 0.77 |
| shared, 3+ users, + skills 0.4 | round 1 | 108 | 0.86 | 0.51 | 0.71 | 1.58 | 0.73 |
| skills, score 0.3 | round 1 | 108 | 0.19 | 0.00 | 0.57 | 0.66 | 0.20 |
| skills, score 0.4 | round 1 | 108 | 0.04 | 0.00 | 0.57 | 0.17 | 0.06 |
| shared, 1+ users | held-out | 36 | 0.88 | 0.44 | 0.67 | 1.92 | 0.50 |
| shared, 3+ users | held-out | 36 | 0.78 | 0.17 | 0.75 | 1.17 | 0.22 |
| shared, 3+ users, + second hop | held-out | 36 | 0.79 | 0.17 | 0.70 | 1.53 | 0.22 |
| skills, score 0.3 | held-out | 36 | 0.15 | 0.00 | 0.67 | 0.33 | 0.17 |

Skills match use cases weakly: the best skill's score per round 1 task has a median of 0.30 and a maximum of 0.48, because a skill's one-line description ("Step-by-step month-end close for the finance team") reads unlike the agent's sentence about one request. A skill also covers about half a flow. On held-out goals the 3-user floor drops the late steps most users skipped, so few lookups get the whole flow.

The verdict is in [finding 56](../../../../eval_docs/knowledge-graph-search/findings-log.md#56-use-cases-shared-across-users-would-give-a-first-try-what-personal-memory-gives-a-third).

# Knowledge-graph search evaluations

Results for the plan in [docs/design/knowledge-graph-search.md](../../docs/design/knowledge-graph-search.md). The tooling and how to run it are in [scripts/brain_eval/README.md](../../scripts/brain_eval/README.md). The rules for filing a run are in [the evaluations README](../README.md). Findings from these runs are in [eval_docs/knowledge-graph-search/findings-log.md](../../eval_docs/knowledge-graph-search/findings-log.md).

## Current baselines

Later arms are compared with these. Arm A is today's search with nothing learned. Phase 1 changes the merged upstream code, so arm B is compared with arm A on the stack built locally from that code.

| What | Run | Headline |
|---|---|---|
| Retrieval, core corpus | [2026-11-29-arm-a-phase1-base](runs/2026-11-29-arm-a-phase1-base/run.md) | Tool capability top-1 0.33, tool name 0.94, server purpose 0.85, skill 0.94 (same as on the prebuilt images) |
| Whole tasks, eval model | [2026-11-29-arm-a-phase1-base](runs/2026-11-29-arm-a-phase1-base/run.md) | Completion 0.64: 0.83, 0.51 and 0.21 with one, two and three tools; hidden 0.53 |
| Quick check, 45 tasks | [2026-11-29-quick-repro-merged](runs/2026-11-29-quick-repro-merged/run.md) | Completion 0.67 in 14 minutes |
| Retrieval, 1,000 tools | [2026-11-29-scale-1000-arm-a](runs/2026-11-29-scale-1000-arm-a/run.md) | As core, except tool capability NDCG@10 0.64 (core 0.68); ladder 0.47 at 25, 0.45 at 50 |
| Retrieval and quick check, 10,000 tools | [2026-11-29-scale-10000-arm-a](runs/2026-11-29-scale-10000-arm-a/run.md) | As core, except tool capability NDCG@10 0.61; quick check completion 0.67 |

The eval model is `nemotron-3.5-lightning:30b` on Ollama, with the settings in `agents/agent.py`. Rerunning the same code changes about 3% of task outcomes, in both directions ([finding 22](../../eval_docs/knowledge-graph-search/findings-log.md#22-the-eval-reproduces-outcomes-not-paths)), so treat a full-run difference inside about 0.02 as noise.

## Arm B: Phase 1a, per-tool search documents

Same build as arm A with only the registry image rebuilt; `SEARCH_TOOL_DOCUMENTS_ENABLED=true`. Arms C and D, which add memory to improved search, are compared with these runs.

| What | Run | Against arm A |
|---|---|---|
| Retrieval and quick check, core | [2026-11-29-arm-b-quick](runs/2026-11-29-arm-b-quick/run.md) | Tool capability top-1 0.33 to 0.85, NDCG@10 +0.21 (interval +0.12 to +0.30); ladder level 1 0.50 to 0.95; other categories unchanged; quick check 0.71 against 0.67, not significant |
| Whole tasks, all 222 | [2026-11-29-arm-b-tasks](runs/2026-11-29-arm-b-tasks/run.md) | Completion 0.649 against 0.640 (interval -0.04 to +0.06): no measurable change |
| Retrieval, 1,000 tools | [2026-11-29-scale-1000-arm-b](runs/2026-11-29-scale-1000-arm-b/run.md) | Tool capability NDCG@10 +0.26 (interval +0.14 to +0.37) |
| Retrieval and quick check, 10,000 tools | [2026-11-29-scale-10000-arm-b](runs/2026-11-29-scale-10000-arm-b/run.md) | Tool capability NDCG@10 +0.23 (interval +0.09 to +0.36); quick check 0.69 against 0.67 |
| What the agent saw | [2026-11-30-agent-view-replay](runs/2026-11-30-agent-view-replay/run.md) | Every expected tool shown on 81% of tasks against 76%; three-tool tasks 31% on both |

The retrieval gain does not reach the agent: its own queries already found most tools, and the misses are unnamed steps of multi-step goals ([finding 26](../../eval_docs/knowledge-graph-search/findings-log.md#26-the-retrieval-gain-does-not-reach-the-agent)).

## All runs

| Date | Run | Kind | Model | Result |
|---|---|---|---|---|
| 2026-11-28 | [retrieval-arm-a-core](runs/2026-11-28-retrieval-arm-a-core/run.md) | Retrieval | none | See current baselines |
| 2026-11-28 | [tasks-arm-a-qwen3-8b](runs/2026-11-28-tasks-arm-a-qwen3-8b/run.md) | Whole tasks, 222 | `qwen3:8b` | Completion 0.37; no three-tool task completed |
| 2026-11-29 | [model-bakeoff](runs/2026-11-29-model-bakeoff/run.md) | Whole tasks, 45 | four models | `nemotron-3.5-lightning` 0.69, `qwen3.6:35b` 0.62, `qwen3:8b` 0.33; `nemotron-3.5-lightning` chosen |
| 2026-11-29 | [nemotron-num-batch](runs/2026-11-29-nemotron-num-batch/run.md) | Whole tasks, 45 | `nemotron-3.5-lightning` | Prompt batch 4,096: 1.6 times faster, same outcome on 44 of 45 tasks |
| 2026-11-29 | [tasks-arm-a-nemotron](runs/2026-11-29-tasks-arm-a-nemotron/run.md) | Whole tasks, 222 | `nemotron-3.5-lightning` | Completion 0.64, +0.27 over `qwen3:8b` (interval +0.21 to +0.33); 60 minutes |
| 2026-11-29 | [quick-repro-check](runs/2026-11-29-quick-repro-check/run.md) | Retrieval and whole tasks, 45 | `nemotron-3.5-lightning` | Same outcome on all 45 tasks and every lookup (30 of 45 task paths); first run of `run_baseline.py` |
| 2026-11-29 | [arm-a-phase1-base](runs/2026-11-29-arm-a-phase1-base/run.md) | Retrieval and whole tasks, 222 | `nemotron-3.5-lightning` | Merged local build: retrieval identical, completion 0.64 on both builds (interval -0.02 to +0.02); arm B's base |
| 2026-11-29 | [quick-repro-merged](runs/2026-11-29-quick-repro-merged/run.md) | Retrieval and whole tasks, 45 | `nemotron-3.5-lightning` | Merged local build: same outcome on all 45 tasks, 25 of 45 paths; arm B's quick base |
| 2026-11-29 | [scale-1000-arm-a](runs/2026-11-29-scale-1000-arm-a/run.md) | Retrieval, 1,007 tools | none | Only tool capability moves: NDCG@10 -0.04 against core (interval -0.10 to 0.00) |
| 2026-11-29 | [scale-10000-arm-a](runs/2026-11-29-scale-10000-arm-a/run.md) | Retrieval and whole tasks, 45, 10,007 tools | `nemotron-3.5-lightning` | Tool capability NDCG@10 -0.07 (interval -0.15 to -0.01); quick check unchanged at 0.67 |
| 2026-11-29 | [arm-b-quick](runs/2026-11-29-arm-b-quick/run.md) | Retrieval and whole tasks, 45 | `nemotron-3.5-lightning` | Arm B: tool capability top-1 0.85 (arm A 0.33); quick check not significant |
| 2026-11-29 | [arm-b-tasks](runs/2026-11-29-arm-b-tasks/run.md) | Whole tasks, 222 | `nemotron-3.5-lightning` | Arm B: completion 0.649 against 0.640, no measurable change |
| 2026-11-29 | [scale-1000-arm-b](runs/2026-11-29-scale-1000-arm-b/run.md) | Retrieval, 1,007 tools | none | Arm B: tool capability NDCG@10 +0.26 |
| 2026-11-29 | [scale-10000-arm-b](runs/2026-11-29-scale-10000-arm-b/run.md) | Retrieval and whole tasks, 45, 10,007 tools | `nemotron-3.5-lightning` | Arm B: tool capability NDCG@10 +0.23; quick check unchanged |
| 2026-11-30 | [agent-view-replay](runs/2026-11-30-agent-view-replay/run.md) | Replay of the agent's queries | none | The agent saw every expected tool on 81% of tasks with arm B, 76% with arm A |
| 2026-11-30 | [gateway-arm-a-tasks](runs/2026-11-30-gateway-arm-a-tasks/run.md) | Whole tasks, 222, gateway client | `nemotron-3.5-lightning` | Arm A: completion 0.635, clean 0.595; 70 tasks loop on the fake servers' empty answers, so not a baseline |
| 2026-11-30 | [gateway-arm-b-tasks](runs/2026-11-30-gateway-arm-b-tasks/run.md) | Whole tasks, 222, gateway client | `nemotron-3.5-lightning` | Arm B: completion 0.635, the same as arm A; clean 0.586; 68 tasks loop, so not a baseline |
| 2026-12-03 | [gateway-realistic-arm-a](runs/2026-12-03-gateway-realistic-arm-a/run.md) | Whole tasks, 222, gateway client, realistic fake servers | `nemotron-3.5-lightning` | Arm A baseline for the gateway client: completion 0.644, clean 0.626; 41 loops, against 70 with empty answers |
| 2026-12-03 | [gateway-realistic-arm-b](runs/2026-12-03-gateway-realistic-arm-b/run.md) | Whole tasks, 222, gateway client, realistic fake servers | `nemotron-3.5-lightning` | Arm B: completion 0.662 (+0.018, interval -0.027 to +0.068), clean 0.644; within noise. Replaced as Phase 2's baseline by corpus-v2-arm-b |
| 2026-12-03 | [corpus-v2-arm-b](runs/2026-12-03-corpus-v2-arm-b/run.md) | Retrieval and whole tasks, 284, extended corpus, gateway client | `nemotron-3.5-lightning` | Arm B: NDCG@10 +0.065 (interval +0.043 to +0.088), near-duplicate top-1 0.80 against 0.40; completion 0.662 (+0.032, interval -0.004 to +0.067). Replaced as Phase 2's baseline by docs-text-arm-b; two scan-disabled servers enabled, flagged |
| 2026-12-04 | [corpus-v2-arm-a](runs/2026-12-04-corpus-v2-arm-a/run.md) | Retrieval and whole tasks, 284, extended corpus, gateway client | `nemotron-3.5-lightning` | Arm A: completion 0.630, clean 0.609; 30 of 32 developer-docs tasks loop (finding 36) |
| 2026-12-04 | [docs-text-arm-b](runs/2026-12-04-docs-text-arm-b/run.md) | Whole tasks, 284, extended corpus, text replies from the docs servers, gateway client | `nemotron-3.5-lightning` | Arm B rerun: docs step-limit hits 30 to 21; completion 0.651, clean 0.630. The 56-task Phase 2 slice moved 0.589 to 0.518 on unchanged tasks (finding 37). Phase 2's baseline; two scan-disabled servers enabled, flagged |
| 2026-12-04 | [graph-link-replay](runs/2026-12-04-graph-link-replay/run.md) | Replay of docs-text-arm-b's 529 queries, views widened by graph links | `nemotron-3.5-lightning` for entities | Hidden tasks rescued of 39: parameters 14, words 10, model entities 5, declared skill tools 17, memory 5 (5 of 14 on the Phase 2 slice, at a tenth of the added tools). Finding 38 |
| 2026-12-04 | [attribution-check](runs/2026-12-04-attribution-check/run.md) | Rules for giving tool calls to searches, on docs-text-arm-b's audit timeline | | Design's rule keeps 74% of a task's tools under its goal search (60% multi-step); chain 15s x5 idle 30s keeps 95% (89%) with no leakage, given a 30 s pause between tasks. Finding 39 |
| 2026-12-04 | [memory-replay](runs/2026-12-04-memory-replay/run.md) | Personal memory thresholds, replayed on docs-text-arm-b's queries | `all-MiniLM-L6-v2` | Design default 0.75/2 recalls almost nothing; chosen 0.5/1 makes every tool visible on 3 more of 56 seen multi-step tasks (0.750 to 0.804), precision 0.48. Finding 40 |
| 2026-12-04 | [brain-arm-c-1](runs/2026-12-04-brain-arm-c-1/run.md) | Whole tasks, 108 tuning then 176 hidden, extended corpus, personal memory on, gateway client | `nemotron-3.5-lightning` | Arm C run 1 of 3: hidden completion 0.631 against 0.602; seen multi-step slice 0.518 to 0.607 (6 won, 1 lost), unseen goals unchanged. Single run, within noise |
| 2026-12-04 | [combined-graph-replay](runs/2026-12-04-combined-graph-replay/run.md) | Replay of docs-text-arm-b's searches with all link kinds merged and capped | `all-MiniLM-L6-v2` | Chosen mix (all realistic kinds, use x2, 3 added) rescues 12 of 39 hidden tasks against memory's 5; 7 of 22 unseen goals, 4 of 14 seen multi-step. Under 2% of added tools are needed. Finding 41 |

## Checking a change

Run the quick check, about 14 minutes. It files itself as a new run folder, with the paired comparison against the current quick baseline in its `run.md`:

```bash
uv run python scripts/brain_eval/run_baseline.py --name quick-<change> --arm B --every 5 \
    --skip-load --skip-skills --skip-retrieval \
    --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-merged/tasks.json
```

To compare two reports already filed, run `scripts/brain_eval/compare_runs.py <baseline> <candidate>`.

The comparison pairs the two runs task by task and prints the difference with a 95% interval, overall and by expected tool count and split. An interval that includes zero means the run cannot tell the change apart from noise; run all 222 tasks before deciding. Retrieval reports compare the same way, on NDCG@10 by default.

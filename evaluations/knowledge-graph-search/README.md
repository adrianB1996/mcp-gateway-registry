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

## Checking a change

Run the quick check, about 14 minutes. It files itself as a new run folder, with the paired comparison against the current quick baseline in its `run.md`:

```bash
uv run python scripts/brain_eval/run_baseline.py --name quick-<change> --arm B --every 5 \
    --skip-load --skip-skills --skip-retrieval \
    --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-merged/tasks.json
```

To compare two reports already filed, run `scripts/brain_eval/compare_runs.py <baseline> <candidate>`.

The comparison pairs the two runs task by task and prints the difference with a 95% interval, overall and by expected tool count and split. An interval that includes zero means the run cannot tell the change apart from noise; run all 222 tasks before deciding. Retrieval reports compare the same way, on NDCG@10 by default.

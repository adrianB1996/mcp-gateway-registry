# 2026-12-04-brain-arm-c-1

## What and why

First of three arm C runs: Phase 1a plus personal memory (`BRAIN_ENABLED=true`, `BRAIN_MIN_SCORE=0.5`, `BRAIN_INFERRED_MIN_OBS=1`, learning on demand only). The run cleared the eval caller's memory, ran the 108 tuning tasks with a 35 s pause between them (`tasks-tuning.json`), ran one learning pass (`learn.json`: 202 searches learned, 156 succeeded, 46 unused, none still open), then ran the 176 hidden tasks with learning frozen (`tasks.json`). The question is whether "worked before" raises completion on the 56 hidden multi-step tasks whose goal appeared in tuning, judged on three runs per arm because that slice moves by about 0.07 between identical runs ([finding 37](../../../../eval_docs/knowledge-graph-search/findings-log.md#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)).

Criteria, set before the results: a gain of about 0.1 on that slice, averaged over three runs per arm, with an interval that excludes zero; no loss on unseen-goal tasks or in clean completion.

This run alone, against docs-text-arm-b: +0.089 on the slice (6 tasks won, 1 lost, interval +0.000 to +0.179), no change on unseen goals. One run per arm cannot settle it; the [three-run comparison](../2026-12-04-brain-arm-c-3/run.md#three-run-comparison) gives +0.030 on the slice, short of the bar ([finding 42](../../../../eval_docs/knowledge-graph-search/findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar)). The retrieval step repeats arm B's, as expected: the brain does not change ranking.

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase2-personal-memory` at `ded72d8d`, with 3 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.7 min, tasks 218.2 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name brain-arm-c-1 --arm C --memory --skip-load --compare-retrieval evaluations/knowledge-graph-search/runs/2026-12-03-corpus-v2-arm-b/retrieval.json --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.80 | 0.90 | 0.97 | 0.87 |
| server-purpose | 36 | 0.81 | 0.89 | 0.94 | 0.87 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 36 | 0.86 | 0.90 | 0.94 | 0.90 |
| tool-name | 117 | 0.95 | 0.95 | 0.96 | 0.95 |

Collision ladder top-1: level 1: 0.95, level 5: 0.85, level 10: 0.80.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 176 task runs, 39 hit an error or limit.

Clean completion 0.61: completed with no call to a tool that changes something unless the task expects it. 33 unrequested writes in 20 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 176 | 0.63 |
| Split hidden | 176 | 0.63 |
| 1 expected tools | 69 | 0.84 |
| 2 expected tools | 68 | 0.62 |
| 3 expected tools | 39 | 0.28 |
| Group amer | 10 | 0.80 |
| Group emea | 10 | 0.60 |

### Comparison, retrieval

```text
retrieval on ndcg: B = brain-arm-c-1, A = 2026-12-03-corpus-v2-arm-b
WARNING: The runs used different corpus files

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 252   0.932   0.932   +0.000  [+0.000, +0.000]        0      0
category:
  near-duplicate                     30   0.895   0.895   +0.000  [+0.000, +0.000]        0      0
  server-purpose                     36   0.889   0.889   +0.000  [+0.000, +0.000]        0      0
  skill                              33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability                    36   0.899   0.899   +0.000  [+0.000, +0.000]        0      0
  tool-name                         117   0.953   0.953   +0.000  [+0.000, +0.000]        0      0
```

### Comparison, tasks

```text
tasks on completed: B = brain-arm-c-1, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.602   0.631   +0.028  [-0.011, +0.074]        9      4
expected tools:
  1                                  69   0.855   0.841   -0.015  [-0.058, +0.029]        1      2
  2                                  68   0.574   0.618   +0.044  [-0.015, +0.118]        4      1
  3                                  39   0.205   0.282   +0.077  [-0.026, +0.179]        4      1
split:
  hidden                            176   0.602   0.631   +0.028  [-0.011, +0.074]        9      4
goal:
  hidden, seen goal                  92   0.620   0.674   +0.054  [-0.000, +0.120]        7      2
  hidden, unseen goal                84   0.583   0.583   +0.000  [-0.048, +0.048]        2      2
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.607   +0.089  [+0.000, +0.179]        6      1
  hidden, seen goal, one step        36   0.778   0.778   +0.000  [-0.083, +0.083]        1      1
```

### Comparison, tasks, clean completed

```text
tasks on clean_completed: B = brain-arm-c-1, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.591   0.608   +0.017  [-0.028, +0.062]       10      7
expected tools:
  1                                  69   0.841   0.797   -0.043  [-0.116, +0.029]        2      5
  2                                  68   0.559   0.603   +0.044  [-0.015, +0.118]        4      1
  3                                  39   0.205   0.282   +0.077  [-0.026, +0.179]        4      1
split:
  hidden                            176   0.591   0.608   +0.017  [-0.028, +0.062]       10      7
goal:
  hidden, seen goal                  92   0.620   0.652   +0.033  [-0.033, +0.109]        7      4
  hidden, unseen goal                84   0.559   0.559   +0.000  [-0.059, +0.059]        3      3
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.607   +0.089  [+0.000, +0.179]        6      1
  hidden, seen goal, one step        36   0.778   0.722   -0.056  [-0.167, +0.056]        1      3
```

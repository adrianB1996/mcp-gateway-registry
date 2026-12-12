# 2026-12-04-brain-arm-c-2

## What and why

Arm C run 2 of 3, set up as [brain-arm-c-1](../2026-12-04-brain-arm-c-1/run.md): Phase 1a plus personal memory (`BRAIN_ENABLED=true`, `BRAIN_MIN_SCORE=0.5`, `BRAIN_INFERRED_MIN_OBS=1`, learning on demand only). It cleared the eval caller's memory, ran the 108 tuning tasks with a 35 s pause between them, ran one learning pass (`learn.json`: 206 searches learned, 140 succeeded, 66 unused, none still open), then ran the 176 hidden tasks with learning frozen. Retrieval was skipped, since the brain does not change ranking and run 1 repeated arm B's retrieval exactly.

This run alone, against docs-text-arm-b: +0.071 on the 56 seen multi-step tasks (6 won, 2 lost), -0.024 on unseen goals, no change overall. The three-run verdict is in [brain-arm-c-3](../2026-12-04-brain-arm-c-3/run.md#three-run-comparison) and [finding 42](../../../../eval_docs/knowledge-graph-search/findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar).

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 3 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 235.4 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name brain-arm-c-2 --arm C --memory --skip-load --skip-retrieval --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 176 task runs, 38 hit an error or limit.

Clean completion 0.58: completed with no call to a tool that changes something unless the task expects it. 26 unrequested writes in 20 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 176 | 0.60 |
| Split hidden | 176 | 0.60 |
| 1 expected tools | 69 | 0.80 |
| 2 expected tools | 68 | 0.59 |
| 3 expected tools | 39 | 0.28 |
| Group amer | 10 | 0.70 |
| Group emea | 10 | 0.50 |

### Comparison, tasks

```text
tasks on completed: B = brain-arm-c-2, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.602   0.602   +0.000  [-0.057, +0.057]       12     12
expected tools:
  1                                  69   0.855   0.797   -0.058  [-0.145, +0.029]        3      7
  2                                  68   0.574   0.588   +0.015  [-0.073, +0.103]        5      4
  3                                  39   0.205   0.282   +0.077  [-0.026, +0.179]        4      1
split:
  hidden                            176   0.602   0.602   +0.000  [-0.057, +0.057]       12     12
goal:
  hidden, seen goal                  92   0.620   0.641   +0.022  [-0.054, +0.109]        8      6
  hidden, unseen goal                84   0.583   0.559   -0.024  [-0.095, +0.048]        4      6
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.589   +0.071  [-0.018, +0.161]        6      2
  hidden, seen goal, one step        36   0.778   0.722   -0.056  [-0.194, +0.083]        2      4
```

### Comparison, tasks, clean completed

```text
tasks on clean_completed: B = brain-arm-c-2, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.591   0.580   -0.011  [-0.062, +0.045]       11     13
expected tools:
  1                                  69   0.841   0.754   -0.087  [-0.174, +0.000]        2      8
  2                                  68   0.559   0.574   +0.015  [-0.073, +0.103]        5      4
  3                                  39   0.205   0.282   +0.077  [-0.026, +0.179]        4      1
split:
  hidden                            176   0.591   0.580   -0.011  [-0.062, +0.045]       11     13
goal:
  hidden, seen goal                  92   0.620   0.641   +0.022  [-0.054, +0.109]        8      6
  hidden, unseen goal                84   0.559   0.512   -0.048  [-0.119, +0.024]        3      7
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.589   +0.071  [-0.018, +0.161]        6      2
  hidden, seen goal, one step        36   0.778   0.722   -0.056  [-0.194, +0.083]        2      4
```

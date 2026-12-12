# 2026-12-04-brain-arm-c-3

## What and why

Arm C run 3 of 3, set up as [brain-arm-c-1](../2026-12-04-brain-arm-c-1/run.md): Phase 1a plus personal memory (`BRAIN_ENABLED=true`, `BRAIN_MIN_SCORE=0.5`, `BRAIN_INFERRED_MIN_OBS=1`, learning on demand only). It cleared the eval caller's memory, ran the 108 tuning tasks with a 35 s pause between them, ran one learning pass (`learn.json`: 225 searches learned, 145 succeeded, 80 unused, none still open), then ran the 176 hidden tasks with learning frozen. Retrieval was skipped, since the brain does not change ranking and run 1 repeated arm B's retrieval exactly.

This run alone, against docs-text-arm-b: +0.036 on the 56 seen multi-step tasks (4 won, 2 lost), -0.048 on unseen goals, -0.017 overall. The three-run verdict is in [brain-arm-c-3](../2026-12-04-brain-arm-c-3/run.md#three-run-comparison) and [finding 42](../../../../eval_docs/knowledge-graph-search/findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar).

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 4 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 257.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name brain-arm-c-3 --arm C --memory --skip-load --skip-retrieval --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 176 task runs, 41 hit an error or limit.

Clean completion 0.57: completed with no call to a tool that changes something unless the task expects it. 38 unrequested writes in 22 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 176 | 0.59 |
| Split hidden | 176 | 0.59 |
| 1 expected tools | 69 | 0.81 |
| 2 expected tools | 68 | 0.54 |
| 3 expected tools | 39 | 0.26 |
| Group amer | 10 | 0.60 |
| Group emea | 10 | 0.60 |

### Comparison, tasks

```text
tasks on completed: B = brain-arm-c-3, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.602   0.585   -0.017  [-0.062, +0.028]        7     10
expected tools:
  1                                  69   0.855   0.812   -0.043  [-0.116, +0.015]        1      4
  2                                  68   0.574   0.544   -0.029  [-0.103, +0.044]        3      5
  3                                  39   0.205   0.256   +0.051  [-0.051, +0.154]        3      1
split:
  hidden                            176   0.602   0.585   -0.017  [-0.062, +0.028]        7     10
goal:
  hidden, seen goal                  92   0.620   0.630   +0.011  [-0.054, +0.076]        5      4
  hidden, unseen goal                84   0.583   0.536   -0.048  [-0.119, +0.012]        2      6
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.554   +0.036  [-0.054, +0.125]        4      2
  hidden, seen goal, one step        36   0.778   0.750   -0.028  [-0.111, +0.056]        1      2
```

### Comparison, tasks, clean completed

```text
tasks on clean_completed: B = brain-arm-c-3, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.591   0.568   -0.023  [-0.068, +0.023]        6     10
expected tools:
  1                                  69   0.841   0.797   -0.043  [-0.116, +0.015]        1      4
  2                                  68   0.559   0.515   -0.044  [-0.118, +0.029]        2      5
  3                                  39   0.205   0.256   +0.051  [-0.051, +0.154]        3      1
split:
  hidden                            176   0.591   0.568   -0.023  [-0.068, +0.023]        6     10
goal:
  hidden, seen goal                  92   0.620   0.620   +0.000  [-0.054, +0.065]        4      4
  hidden, unseen goal                84   0.559   0.512   -0.048  [-0.119, +0.012]        2      6
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.536   +0.018  [-0.054, +0.089]        3      2
  hidden, seen goal, one step        36   0.778   0.750   -0.028  [-0.111, +0.056]        1      2
```

### Three-run comparison

Arm C runs 1 to 3 against arm B's docs-text-arm-b, corpus-v2-arm-b and brain-arm-b-hidden-3, each task's score being its mean over its arm's three runs.

```bash
uv run python scripts/brain_eval/compare_runs.py evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json evaluations/knowledge-graph-search/runs/2026-12-04-brain-arm-c-1/tasks.json --also-a evaluations/knowledge-graph-search/runs/2026-12-03-corpus-v2-arm-b/tasks.json --also-a evaluations/knowledge-graph-search/runs/2026-12-05-brain-arm-b-hidden-3/tasks.json --also-b evaluations/knowledge-graph-search/runs/2026-12-04-brain-arm-c-2/tasks.json --also-b evaluations/knowledge-graph-search/runs/2026-12-04-brain-arm-c-3/tasks.json --metric completed
```

```text
tasks on completed: B = 2026-12-04-brain-arm-c-1 and 2 more, A = 2026-12-04-docs-text-arm-b and 2 more
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.612   0.606   -0.006  [-0.036, +0.026]       13     16
expected tools:
  1                                  69   0.845   0.816   -0.029  [-0.082, +0.015]        4      5
  2                                  68   0.618   0.583   -0.034  [-0.073, +0.005]        3     10
  3                                  39   0.188   0.274   +0.086  [+0.017, +0.171]        6      1
split:
  hidden                            176   0.612   0.606   -0.006  [-0.036, +0.026]       13     16
goal:
  hidden, seen goal                  92   0.645   0.649   +0.004  [-0.040, +0.051]        7      9
  hidden, unseen goal                84   0.575   0.559   -0.016  [-0.059, +0.024]        6      7
seen goal:
  hidden, seen goal, multi-step      56   0.554   0.583   +0.030  [-0.030, +0.095]        6      6
  hidden, seen goal, one step        36   0.787   0.750   -0.037  [-0.102, +0.009]        1      3
```

Clean completion:

```text
tasks on clean_completed: B = 2026-12-04-brain-arm-c-1 and 2 more, A = 2026-12-04-docs-text-arm-b and 2 more
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.595   0.585   -0.009  [-0.042, +0.023]       14     18
expected tools:
  1                                  69   0.826   0.783   -0.043  [-0.101, +0.010]        5      8
  2                                  68   0.593   0.564   -0.029  [-0.069, +0.010]        3      9
  3                                  39   0.188   0.274   +0.086  [+0.017, +0.171]        6      1
split:
  hidden                            176   0.595   0.585   -0.009  [-0.042, +0.023]       14     18
goal:
  hidden, seen goal                  92   0.634   0.638   +0.004  [-0.043, +0.051]        8     10
  hidden, unseen goal                84   0.552   0.528   -0.024  [-0.071, +0.020]        6      8
seen goal:
  hidden, seen goal, multi-step      56   0.542   0.577   +0.036  [-0.018, +0.101]        6      5
  hidden, seen goal, one step        36   0.778   0.732   -0.046  [-0.120, +0.018]        2      5
```

The gain sits on seen-goal tasks that need three tools, split by hand from the same task files (each task's mean over three runs per arm):

| Hidden slice | Tasks | Arm B | Arm C | Change | Won / lost |
|---|---|---|---|---|---|
| Seen goal, three tools | 15 | 0.178 | 0.378 | +0.200 | 4 / 0 |
| Seen goal, two tools | 41 | 0.691 | 0.659 | -0.033 | 2 / 6 |
| Unseen goal, three tools | 24 | 0.194 | 0.208 | +0.014 | 2 / 1 |
| Unseen goal, two tools | 27 | 0.506 | 0.469 | -0.037 | 1 / 4 |

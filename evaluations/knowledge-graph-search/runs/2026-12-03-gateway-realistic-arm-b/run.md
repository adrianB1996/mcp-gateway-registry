# 2026-12-03-gateway-realistic-arm-b

## What and why

Arm B, all 222 tasks, with the generic gateway client and the realistic fake servers, against [gateway-realistic-arm-a](../2026-12-03-gateway-realistic-arm-a/run.md): the same image with tool documents on.

Completion 0.662 against 0.644 (paired +0.018, interval -0.027 to +0.068; 16 tasks better, 12 worse). Clean completion 0.644 against 0.626 (+0.018, interval -0.032 to +0.068). Single-tool tasks gain most (+0.040, interval -0.016 to +0.103). 39 tasks hit the step limit, against 41. The difference is within noise, as with the legacy agent ([finding 32](../../../../eval_docs/knowledge-graph-search/findings-log.md#32-with-realistic-data-the-gateway-client-runs-are-the-baseline-and-phase-1a-still-does-not-move-completion)).

## Setup

| | |
|---|---|
| Date | 2026-12-03 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 36 uncommitted file changes |
| Corpus | core, SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 108.5 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name gateway-realistic-arm-b --arm B --skip-retrieval --skip-load --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-03-gateway-realistic-arm-a/tasks.json
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 222 task runs, 39 hit an error or limit.

Clean completion 0.64: completed with no call to a tool that changes something unless the task expects it. 37 unrequested writes in 20 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.66 |
| Split hidden | 124 | 0.60 |
| Split tuning | 98 | 0.73 |
| 1 expected tools | 126 | 0.83 |
| 2 expected tools | 57 | 0.56 |
| 3 expected tools | 39 | 0.28 |
| Group amer | 18 | 0.61 |
| Group emea | 18 | 0.78 |

### Comparison, tasks

```text
tasks on completed: B = gateway-realistic-arm-b, A = 2026-12-03-gateway-realistic-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     222   0.644   0.662   +0.018  [-0.027, +0.068]       16     12
expected tools:
  1                     126   0.786   0.825   +0.040  [-0.016, +0.103]       10      5
  2                      57   0.579   0.561   -0.018  [-0.140, +0.088]        5      6
  3                      39   0.282   0.282   +0.000  [-0.077, +0.077]        1      1
split:
  hidden                124   0.597   0.605   +0.008  [-0.065, +0.081]       10      9
  tuning                 98   0.704   0.735   +0.031  [-0.031, +0.092]        6      3
```

### Comparison, tasks, clean completed

```text
tasks on clean_completed: B = gateway-realistic-arm-b, A = 2026-12-03-gateway-realistic-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     222   0.626   0.644   +0.018  [-0.032, +0.068]       18     14
expected tools:
  1                     126   0.770   0.818   +0.048  [-0.016, +0.111]       12      6
  2                      57   0.544   0.509   -0.035  [-0.158, +0.088]        5      7
  3                      39   0.282   0.282   +0.000  [-0.077, +0.077]        1      1
split:
  hidden                124   0.581   0.581   +0.000  [-0.073, +0.073]       11     11
  tuning                 98   0.684   0.725   +0.041  [-0.020, +0.102]        7      3
```

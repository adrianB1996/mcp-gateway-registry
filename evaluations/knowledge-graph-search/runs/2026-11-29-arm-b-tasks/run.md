# 2026-11-29-arm-b-tasks

## What and why

Arm B, all 222 tasks: Phase 1a, per-tool search documents, on the same merged local build as [arm-a-phase1-base](../2026-11-29-arm-a-phase1-base/run.md) with only the registry image rebuilt. The corpus was already loaded by [arm-b-quick](../2026-11-29-arm-b-quick/run.md), whose load step built the tool documents.

Completion is 0.649 against 0.640 (paired +0.009, interval -0.041 to +0.059): no measurable change, although 34 tasks changed outcome (18 better, 16 worse), far more than the 6 of a plain rerun. The agent searched less (1.25 searches a task against 1.59) and made more extra calls (211 against 163); 11 tasks hit an error or the step limit, against 7. A replay of the agent's own queries shows why the retrieval gain does not carry over: the agent's short queries already found the right tools 78% of the time on arm A, and most remaining misses are steps of a multi-step goal that the request never names, which the agent never searches for. See [finding 26](../../../../eval_docs/knowledge-graph-search/findings-log.md#26-the-retrieval-gain-does-not-reach-the-agent) and the [agent view replay](../2026-11-30-agent-view-replay/run.md).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 11 uncommitted file changes |
| Corpus | core, SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 62.5 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name arm-b-tasks --arm B --skip-retrieval --skip-load --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/tasks.json
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 222 task runs, 11 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.65 |
| Split hidden | 124 | 0.56 |
| Split tuning | 98 | 0.77 |
| 1 expected tools | 126 | 0.85 |
| 2 expected tools | 57 | 0.53 |
| 3 expected tools | 39 | 0.18 |
| Group amer | 18 | 0.44 |
| Group emea | 18 | 0.83 |

### Comparison, tasks

```text
tasks on completed: B = arm-b-tasks, A = 2026-11-29-arm-a-phase1-base

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     222   0.640   0.649   +0.009  [-0.041, +0.059]       18     16
expected tools:
  1                     126   0.833   0.849   +0.016  [-0.048, +0.079]        9      7
  2                      57   0.509   0.526   +0.018  [-0.088, +0.140]        6      5
  3                      39   0.205   0.179   -0.026  [-0.154, +0.103]        3      4
split:
  hidden                124   0.532   0.556   +0.024  [-0.048, +0.097]       12      9
  tuning                 98   0.775   0.765   -0.010  [-0.082, +0.061]        6      7
```

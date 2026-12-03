# 2026-11-30-gateway-arm-b-tasks

## What and why

Arm B, all 222 tasks, with the generic gateway client, against [gateway-arm-a-tasks](../2026-11-30-gateway-arm-a-tasks/run.md): the same image with tool documents on.

Completion 0.635 on both arms (paired +0.000, interval -0.045 to +0.045; 12 tasks better, 12 worse). Clean completion 0.586 against 0.595 (interval -0.059 to +0.041). The agent fetched a skill on 42 tasks. 68 tasks hit the step limit, all of them loops. The fake MCP servers answer every call with a bare acknowledgement and no data, and this client, unlike the legacy one, tries to answer the user's question, so it often keeps searching and calling until the 25-step limit; read-only tasks hit it 48% of the time. Treat this run as evidence of that, not as a baseline ([finding 31](../../../../eval_docs/knowledge-graph-search/findings-log.md#31-the-gateway-client-loops-on-the-fake-servers-empty-answers)).

## Setup

| | |
|---|---|
| Date | 2026-11-30 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 32 uncommitted file changes |
| Corpus | core, SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 119.7 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name gateway-arm-b-tasks --arm B --skip-retrieval --skip-load --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-30-gateway-arm-a-tasks/tasks.json
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 222 task runs, 68 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.64 |
| Split hidden | 124 | 0.56 |
| Split tuning | 98 | 0.73 |
| 1 expected tools | 126 | 0.83 |
| 2 expected tools | 57 | 0.49 |
| 3 expected tools | 39 | 0.23 |
| Group amer | 18 | 0.61 |
| Group emea | 18 | 0.72 |

### Comparison, tasks

```text
tasks on completed: B = gateway-arm-b-tasks, A = 2026-11-30-gateway-arm-a-tasks

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     222   0.635   0.635   +0.000  [-0.045, +0.045]       12     12
expected tools:
  1                     126   0.802   0.825   +0.024  [-0.024, +0.071]        6      3
  2                      57   0.579   0.491   -0.088  [-0.210, +0.018]        3      8
  3                      39   0.179   0.231   +0.051  [-0.051, +0.154]        3      1
split:
  hidden                124   0.589   0.556   -0.032  [-0.089, +0.024]        4      8
  tuning                 98   0.694   0.735   +0.041  [-0.031, +0.112]        8      4
```

### Comparison, tasks, clean completed

Added after the run with `compare_runs.py --metric clean_completed`; the run started before clean completion existed.

```text
tasks on clean_completed: B = 2026-11-30-gateway-arm-b-tasks, A = 2026-11-30-gateway-arm-a-tasks

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     222   0.595   0.586   -0.009  [-0.059, +0.041]       15     17
expected tools:
  1                     126   0.754   0.754   +0.000  [-0.064, +0.064]        9      9
  2                      57   0.526   0.456   -0.070  [-0.175, +0.035]        3      7
  3                      39   0.179   0.231   +0.051  [-0.051, +0.154]        3      1
split:
  hidden                124   0.556   0.484   -0.073  [-0.137, -0.008]        4     13
  tuning                 98   0.643   0.714   +0.071  [+0.000, +0.153]       11      4
```

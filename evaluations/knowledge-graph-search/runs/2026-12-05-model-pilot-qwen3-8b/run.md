# 2026-12-05-model-pilot-qwen3-8b

## What and why

Model pilot for the learning-curve eval ([finding 44](../../../../eval_docs/knowledge-graph-search/findings-log.md#44-gemma412b-fits-the-12-gb-gpu-and-matches-nemotron-at-half-the-time-per-task)). Can a model that fits the 12 GB GPU replace `nemotron-3.5-lightning:30b`, which runs about 60% from RAM and took about four hours per Phase 2 run? Quick check on arm B with the brain off (`BRAIN_ENABLED=false`): every fifth task of the extended corpus, 57 tasks, generic gateway client, 32,768-token context, thinking off, compared on the same 57 tasks with nemotron's [docs-text-arm-b](../2026-12-04-docs-text-arm-b/run.md). The candidates are the models that fit in 12 GB and did best on tool use in the AgentFloor benchmark (arXiv 2605.00334): `qwen3:8b`, `ministral-3:8b`, `gemma4:12b` and `qwen3:14b`. On 57 tasks the 95% interval of a difference is about 0.12 either way, so this check separates models only by large margins.

Completion 0.12 against nemotron's 0.56 (1 won, 26 lost), median 3.9 s per task. It called no tool on 42 of 57 tasks and answered from its own knowledge, so it is fast because it does not try. With this context, 10.4 of its 11.8 GB were on the GPU. Rejected.

## Setup

| | |
|---|---|
| Date | 2026-12-05 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 13 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 5 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 9.2 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name model-pilot-qwen3-8b --arm B --model qwen3:8b --every 5 --skip-load --skip-retrieval --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
```

## Results

### Whole tasks

Model `qwen3:8b`, digest `500a1f067a9f`. 57 task runs, 4 hit an error or limit.

Clean completion 0.12: completed with no call to a tool that changes something unless the task expects it. 1 unrequested writes in 1 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 57 | 0.12 |
| Split hidden | 38 | 0.18 |
| Split tuning | 19 | 0.00 |
| 1 expected tools | 24 | 0.17 |
| 2 expected tools | 21 | 0.10 |
| 3 expected tools | 12 | 0.08 |
| Group amer | 4 | 0.00 |
| Group emea | 3 | 0.00 |

### Comparison, tasks

```text
tasks on completed: B = model-pilot-qwen3-8b, A = 2026-12-04-docs-text-arm-b
WARNING: The runs used different models: nemotron-3.5-lightning:30b and qwen3:8b. That compares models, not search
Unpaired items left out: 227 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  57   0.561   0.123   -0.439  [-0.579, -0.298]        1     26
expected tools:
  1                                  24   0.875   0.167   -0.708  [-0.875, -0.542]        0     17
  2                                  21   0.381   0.095   -0.286  [-0.476, -0.095]        0      6
  3                                  12   0.250   0.083   -0.167  [-0.500, +0.167]        1      3
split:
  hidden                             38   0.605   0.184   -0.421  [-0.605, -0.263]        1     17
  tuning                             19   0.474   0.000   -0.474  [-0.684, -0.263]        0      9
goal:
  hidden, seen goal                  18   0.611   0.167   -0.444  [-0.722, -0.167]        1      9
  hidden, unseen goal                20   0.600   0.200   -0.400  [-0.600, -0.200]        0      8
seen goal:
  hidden, seen goal, multi-step      11   0.364   0.091   -0.273  [-0.636, +0.091]        1      4
  hidden, seen goal, one step         7   1.000   0.286   -0.714  [-1.000, -0.429]        0      5
```

### Comparison, tasks, clean completed

```text
tasks on clean_completed: B = model-pilot-qwen3-8b, A = 2026-12-04-docs-text-arm-b
WARNING: The runs used different models: nemotron-3.5-lightning:30b and qwen3:8b. That compares models, not search
Unpaired items left out: 227 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  57   0.526   0.123   -0.404  [-0.544, -0.263]        1     24
expected tools:
  1                                  24   0.792   0.167   -0.625  [-0.792, -0.417]        0     15
  2                                  21   0.381   0.095   -0.286  [-0.476, -0.095]        0      6
  3                                  12   0.250   0.083   -0.167  [-0.500, +0.167]        1      3
split:
  hidden                             38   0.605   0.184   -0.421  [-0.605, -0.263]        1     17
  tuning                             19   0.368   0.000   -0.368  [-0.579, -0.158]        0      7
goal:
  hidden, seen goal                  18   0.611   0.167   -0.444  [-0.722, -0.167]        1      9
  hidden, unseen goal                20   0.600   0.200   -0.400  [-0.600, -0.200]        0      8
seen goal:
  hidden, seen goal, multi-step      11   0.364   0.091   -0.273  [-0.636, +0.091]        1      4
  hidden, seen goal, one step         7   1.000   0.286   -0.714  [-1.000, -0.429]        0      5
```

# 2026-12-05-model-pilot-gemma4-12b

## What and why

Model pilot for the learning-curve eval ([finding 44](../../../../eval_docs/knowledge-graph-search/findings-log.md#44-gemma412b-fits-the-12-gb-gpu-and-matches-nemotron-at-half-the-time-per-task)). Can a model that fits the 12 GB GPU replace `nemotron-3.5-lightning:30b`, which runs about 60% from RAM and took about four hours per Phase 2 run? Quick check on arm B with the brain off (`BRAIN_ENABLED=false`): every fifth task of the extended corpus, 57 tasks, generic gateway client, 32,768-token context, thinking off, compared on the same 57 tasks with nemotron's [docs-text-arm-b](../2026-12-04-docs-text-arm-b/run.md). The candidates are the models that fit in 12 GB and did best on tool use in the AgentFloor benchmark (arXiv 2605.00334): `qwen3:8b`, `ministral-3:8b`, `gemma4:12b` and `qwen3:14b`. On 57 tasks the 95% interval of a difference is about 0.12 either way, so this check separates models only by large margins.

Completion 0.56, the same as nemotron (6 won, 6 lost), clean 0.56 against 0.53, multi-step 0.30 against 0.33, three-tool 0.17 against 0.25 (12 tasks), median 14.3 s against 30.6 s; the check took 15.6 minutes. It searched on every task and called no tool that does not exist. Ollama's log shows 46 of its 49 layers on the GPU: the eval's 4,096-token prompt batch needs a buffer that left no room for the rest. A later check found that a batch of 512 fits every layer and makes a task about three times faster, so this run understates the model's speed ([finding 44](../../../../eval_docs/knowledge-graph-search/findings-log.md#44-gemma412b-fits-the-12-gb-gpu-and-matches-nemotron-at-half-the-time-per-task)). Ollama's own size figure for this model (3.4 GB, later 1.2 GB) is wrong and not used. Chosen as the eval model.

## Setup

| | |
|---|---|
| Date | 2026-12-05 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 15 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 5 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 15.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name model-pilot-gemma4-12b --arm B --model gemma4:12b --every 5 --skip-load --skip-retrieval --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 57 task runs, 5 hit an error or limit.

Clean completion 0.56: completed with no call to a tool that changes something unless the task expects it. 3 unrequested writes in 3 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 57 | 0.56 |
| Split hidden | 38 | 0.58 |
| Split tuning | 19 | 0.53 |
| 1 expected tools | 24 | 0.92 |
| 2 expected tools | 21 | 0.38 |
| 3 expected tools | 12 | 0.17 |
| Group amer | 4 | 0.75 |
| Group emea | 3 | 1.00 |

### Comparison, tasks

```text
tasks on completed: B = model-pilot-gemma4-12b, A = 2026-12-04-docs-text-arm-b
WARNING: The runs used different models: nemotron-3.5-lightning:30b and gemma4:12b. That compares models, not search
Unpaired items left out: 227 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  57   0.561   0.561   +0.000  [-0.123, +0.123]        6      6
expected tools:
  1                                  24   0.875   0.917   +0.042  [-0.083, +0.167]        2      1
  2                                  21   0.381   0.381   +0.000  [-0.238, +0.238]        3      3
  3                                  12   0.250   0.167   -0.083  [-0.333, +0.167]        1      2
split:
  hidden                             38   0.605   0.579   -0.026  [-0.158, +0.105]        3      4
  tuning                             19   0.474   0.526   +0.053  [-0.158, +0.263]        3      2
goal:
  hidden, seen goal                  18   0.611   0.722   +0.111  [-0.111, +0.333]        3      1
  hidden, unseen goal                20   0.600   0.450   -0.150  [-0.300, +0.000]        0      3
seen goal:
  hidden, seen goal, multi-step      11   0.364   0.545   +0.182  [-0.182, +0.545]        3      1
  hidden, seen goal, one step         7   1.000   1.000   +0.000  [+0.000, +0.000]        0      0
```

### Comparison, tasks, clean completed

```text
tasks on clean_completed: B = model-pilot-gemma4-12b, A = 2026-12-04-docs-text-arm-b
WARNING: The runs used different models: nemotron-3.5-lightning:30b and gemma4:12b. That compares models, not search
Unpaired items left out: 227 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  57   0.526   0.561   +0.035  [-0.088, +0.158]        8      6
expected tools:
  1                                  24   0.792   0.917   +0.125  [-0.042, +0.292]        4      1
  2                                  21   0.381   0.381   +0.000  [-0.238, +0.238]        3      3
  3                                  12   0.250   0.167   -0.083  [-0.333, +0.167]        1      2
split:
  hidden                             38   0.605   0.579   -0.026  [-0.158, +0.105]        3      4
  tuning                             19   0.368   0.526   +0.158  [-0.105, +0.421]        5      2
goal:
  hidden, seen goal                  18   0.611   0.722   +0.111  [-0.111, +0.333]        3      1
  hidden, unseen goal                20   0.600   0.450   -0.150  [-0.300, +0.000]        0      3
seen goal:
  hidden, seen goal, multi-step      11   0.364   0.545   +0.182  [-0.182, +0.545]        3      1
  hidden, seen goal, one step         7   1.000   1.000   +0.000  [+0.000, +0.000]        0      0
```

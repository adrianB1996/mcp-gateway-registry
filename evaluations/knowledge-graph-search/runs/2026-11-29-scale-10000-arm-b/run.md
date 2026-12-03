# 2026-11-29-scale-10000-arm-b

## What and why

Arm B on the corpus padded to 10,007 tools, retrieval and the 45-task quick check, against [scale-10000-arm-a](../2026-11-29-scale-10000-arm-a/run.md). About 9,840 filler tool documents were embedded during the load and removed afterwards with their servers.

Tool capability NDCG@10 rose from 0.61 to 0.84 (paired +0.229, interval +0.092 to +0.361), with top-1 0.76 (arm A 0.33); every other category is unchanged, so the gain holds at ten thousand tools. The quick check completed 0.69 against 0.67 (interval -0.09 to +0.13), no measurable change, as on the core corpus. Loading and searching took 14.7 minutes against 12.6 on arm A (about two minutes of tool embeddings); the 45 tasks took 13.4 minutes against 13.5, so ranking every tool document in Python on each search did not slow the agent noticeably at this size. See [finding 25](../../../../eval_docs/knowledge-graph-search/findings-log.md#25-per-tool-documents-fix-the-retrieval-gap-at-every-scale).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 13 uncommitted file changes |
| Corpus | 10000 tools, SHA-256 `d22746dd16ed...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 5 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 14.7 min, tasks 13.4 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-10000-arm-b --arm B --every 5 --corpus /tmp/brain-eval/corpus_10000.json --skill-base-url https://github.com/adrianB1996/mcp-gateway-registry/blob/main/tests/fixtures/brain_eval/skills --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-29-scale-10000-arm-a/retrieval.json --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-scale-10000-arm-a/tasks.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| server-purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 33 | 0.76 | 0.84 | 0.91 | 0.83 |
| tool-name | 97 | 0.95 | 0.95 | 0.95 | 0.95 |

Collision ladder top-1: level 1: 0.93, level 5: 0.93, level 10: 0.93, level 25: 0.93, level 50: 0.93.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 45 task runs, 3 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 45 | 0.69 |
| Split hidden | 24 | 0.62 |
| Split tuning | 21 | 0.76 |
| 1 expected tools | 25 | 0.92 |
| 2 expected tools | 12 | 0.50 |
| 3 expected tools | 8 | 0.25 |
| Group amer | 3 | 1.00 |
| Group emea | 4 | 0.75 |

### Comparison, retrieval

```text
retrieval on ndcg: B = scale-10000-arm-b, A = 2026-11-29-scale-10000-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     196   0.887   0.928   +0.041  [+0.015, +0.067]       19      3
category:
  server-purpose         33   0.902   0.902   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability        33   0.615   0.844   +0.229  [+0.092, +0.361]       18      3
  tool-name              97   0.945   0.949   +0.004  [+0.000, +0.011]        1      0
```

### Comparison, tasks

```text
tasks on completed: B = scale-10000-arm-b, A = 2026-11-29-scale-10000-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                      45   0.667   0.689   +0.022  [-0.089, +0.133]        4      3
expected tools:
  1                      25   0.880   0.920   +0.040  [-0.080, +0.160]        2      1
  2                      12   0.583   0.500   -0.083  [-0.333, +0.167]        1      2
  3                       8   0.125   0.250   +0.125  [+0.000, +0.375]        1      0
split:
  hidden                 24   0.667   0.625   -0.042  [-0.167, +0.083]        1      2
  tuning                 21   0.667   0.762   +0.095  [-0.095, +0.286]        3      1
```

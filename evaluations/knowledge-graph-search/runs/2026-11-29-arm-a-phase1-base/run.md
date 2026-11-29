# 2026-11-29-arm-a-phase1-base

## What and why

Arm A, core corpus, on the stack built locally from upstream `main` merged into this branch. Phase 1 changes this code, so arm B has to be compared with arm A on the same build, not with the earlier arm A on prebuilt images. This run is that base, and it doubles as an A/A test: the search code the agent sees is the same as in [tasks-arm-a-nemotron](../2026-11-29-tasks-arm-a-nemotron/run.md), so any difference is noise.

Retrieval matched the earlier arm A on all 196 lookups. Whole-task completion was 0.640 on both, paired difference +0.000 with interval -0.022 to +0.022: three tasks went each way. But only 133 of 222 tasks made exactly the same calls and searches, so the eval reproduces outcomes, not paths ([finding 22](../../../../eval_docs/knowledge-graph-search/findings-log.md#22-the-eval-reproduces-outcomes-not-paths)). The first task hit an intermittent llama-server load failure, which now has a warm-up step ([finding 23](../../../../eval_docs/knowledge-graph-search/findings-log.md#23-llama-server-sometimes-fails-to-load-the-model)).

This is the full-run baseline for arm B.

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `2fed1f35`, with 15 uncommitted file changes |
| Corpus | SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c29f571c1fe5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.6 min, tasks 65.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name arm-a-phase1-base --skill-base-url https://github.com/adrianB1996/mcp-gateway-registry/blob/main/tests/fixtures/brain_eval/skills --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-tasks-arm-a-nemotron/report.json --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-28-retrieval-arm-a-core/report.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| server-purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 33 | 0.33 | 0.68 | 0.92 | 0.61 |
| tool-name | 97 | 0.94 | 0.94 | 0.95 | 0.94 |

Collision ladder top-1: level 1: 0.50, level 5: 0.50, level 10: 0.50.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 222 task runs, 7 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.64 |
| Split hidden | 124 | 0.53 |
| Split tuning | 98 | 0.78 |
| 1 expected tools | 126 | 0.83 |
| 2 expected tools | 57 | 0.51 |
| 3 expected tools | 39 | 0.21 |
| Group amer | 18 | 0.67 |
| Group emea | 18 | 0.56 |

### Comparison, retrieval

```text
retrieval on ndcg: B = arm-a-phase1-base, A = 2026-11-28-retrieval-arm-a-core

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     196   0.899   0.899   +0.000  [+0.000, +0.000]        0      0
category:
  server-purpose         33   0.902   0.902   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability        33   0.684   0.684   +0.000  [+0.000, +0.000]        0      0
  tool-name              97   0.945   0.945   +0.000  [+0.000, +0.000]        0      0
```

### Comparison, tasks

```text
tasks on completed: B = arm-a-phase1-base, A = 2026-11-29-tasks-arm-a-nemotron

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     222   0.640   0.640   +0.000  [-0.022, +0.022]        3      3
expected tools:
  1                     126   0.841   0.833   -0.008  [-0.024, +0.000]        0      1
  2                      57   0.491   0.509   +0.018  [-0.053, +0.088]        3      2
  3                      39   0.205   0.205   +0.000  [+0.000, +0.000]        0      0
split:
  hidden                124   0.532   0.532   +0.000  [-0.040, +0.040]        3      3
  tuning                 98   0.775   0.775   +0.000  [+0.000, +0.000]        0      0
```

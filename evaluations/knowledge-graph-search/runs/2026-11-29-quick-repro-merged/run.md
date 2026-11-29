# 2026-11-29-quick-repro-merged

## What and why

The 45-task quick check on the merged local build, compared with the same 45 tasks on the prebuilt images ([nemotron-num-batch](../2026-11-29-nemotron-num-batch/run.md)). It was run to tell whether the 89 changed paths in [arm-a-phase1-base](../2026-11-29-arm-a-phase1-base/run.md) came from the build or from run-to-run variation.

All 45 outcomes matched, and the retrieval lookups (without skills) matched exactly. Only 25 of 45 tasks took the same path. The earlier repro check on the prebuilt images matched 30 of 45 paths, so the build does not change paths much more than a plain rerun does ([finding 22](../../../../eval_docs/knowledge-graph-search/findings-log.md#22-the-eval-reproduces-outcomes-not-paths)). The first task again hit the llama-server load failure ([finding 23](../../../../eval_docs/knowledge-graph-search/findings-log.md#23-llama-server-sometimes-fails-to-load-the-model)).

This is the quick-check baseline for arm B.

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `2fed1f35`, with 16 uncommitted file changes |
| Corpus | SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 5 |
| Image, registry | `brain-eval-registry, id sha256:c29f571c1fe5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.3 min, tasks 13.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name quick-repro-merged --every 5 --skip-load --skip-skills --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-nemotron-num-batch/report.json --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/retrieval.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| server-purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| tool-capability | 33 | 0.33 | 0.68 | 0.92 | 0.61 |
| tool-name | 97 | 0.94 | 0.94 | 0.95 | 0.94 |

Collision ladder top-1: level 1: 0.50, level 5: 0.50, level 10: 0.50.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 45 task runs, 2 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 45 | 0.67 |
| Split hidden | 24 | 0.62 |
| Split tuning | 21 | 0.71 |
| 1 expected tools | 25 | 0.84 |
| 2 expected tools | 12 | 0.67 |
| 3 expected tools | 8 | 0.12 |
| Group amer | 3 | 1.00 |
| Group emea | 4 | 0.25 |

### Comparison, retrieval

```text
retrieval on ndcg: B = quick-repro-merged, A = 2026-11-29-arm-a-phase1-base
Unpaired items left out: 33 only in A, 0 only in B

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     163   0.883   0.883   +0.000  [+0.000, +0.000]        0      0
category:
  server-purpose         33   0.902   0.902   +0.000  [+0.000, +0.000]        0      0
  tool-capability        33   0.684   0.684   +0.000  [+0.000, +0.000]        0      0
  tool-name              97   0.945   0.945   +0.000  [+0.000, +0.000]        0      0
```

### Comparison, tasks

```text
tasks on completed: B = quick-repro-merged, A = 2026-11-29-nemotron-num-batch

slice                     n       A       B    B - A  95% interval       B wins A wins
all                      45   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
expected tools:
  1                      25   0.840   0.840   +0.000  [+0.000, +0.000]        0      0
  2                      12   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  3                       8   0.125   0.125   +0.000  [+0.000, +0.000]        0      0
split:
  hidden                 24   0.625   0.625   +0.000  [+0.000, +0.000]        0      0
  tuning                 21   0.714   0.714   +0.000  [+0.000, +0.000]        0      0
```

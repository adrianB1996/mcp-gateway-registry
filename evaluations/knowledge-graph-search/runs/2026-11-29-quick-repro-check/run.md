# 2026-11-29-quick-repro-check

## What and why

The first real run of `run_baseline.py`, and a check that the eval reproduces. It reruns the retrieval lookups (without skills) and the 45-task quick check with the same code, model and settings as the filed baselines, and compares the two.

Both reproduced exactly: every lookup scored the same, and all 45 tasks had the same outcome. At temperature 0 with fixed settings the eval is deterministic on this machine, so a later arm's paired difference reflects the change, not run-to-run noise.

Correction, later the same day: outcomes matched, but only 30 of the 45 tasks made exactly the same calls and searches, and on all 222 tasks about 3% of outcomes change between runs. See [finding 22](../../../../eval_docs/knowledge-graph-search/findings-log.md#22-the-eval-reproduces-outcomes-not-paths).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Images | Prebuilt upstream `latest`, built 2026-11-24, pulled 2026-11-28: registry `sha256:00163b31bab9`, auth-server `sha256:2fc42049b46a`, mcpgw `sha256:84a3dc43f121` (recorded afterwards from the running stack, which was not re-pulled between runs) |
| Code | `feat/brain-eval-task-runner` at `0e386a25`, with 17 uncommitted file changes |
| Corpus | SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 5 |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.3 min, tasks 13.9 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name quick-repro-check --every 5 --skip-load --skip-skills --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-nemotron-num-batch/report.json --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-28-retrieval-arm-a-core/report.json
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

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 45 task runs, 3 hit an error or limit.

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
retrieval on ndcg: B = quick-repro-check, A = 2026-11-28-retrieval-arm-a-core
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
tasks on completed: B = quick-repro-check, A = 2026-11-29-nemotron-num-batch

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

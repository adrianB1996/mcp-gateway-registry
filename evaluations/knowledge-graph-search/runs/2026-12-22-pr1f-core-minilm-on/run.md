# 2026-12-22-pr1f-core-minilm-on

## What and why

Written by run_baseline.py. Replace this line with what the run tests and why.

## Setup

| | |
|---|---|
| Date | 2026-12-22 |
| Code | `feat/brain-phase2-personal-memory` at `db8fa361`, with 14 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry:pr1-final, id sha256:e69342a705f2` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 1.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name pr1f-core-minilm-on --arm minilm-tooldocs-on --skip-tasks --skip-skills --date 2026-12-22 --compare-retrieval evaluations/knowledge-graph-search/runs/2026-12-22-pr1n-core-minilm-off/retrieval.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.53 | 0.59 | 0.63 | 0.57 |
| server-purpose | 36 | 0.83 | 0.90 | 0.94 | 0.88 |
| tool-capability | 36 | 0.86 | 0.93 | 1.00 | 0.92 |
| tool-name | 117 | 0.96 | 0.96 | 0.96 | 0.96 |

Collision ladder top-1: level 1: 1.00, level 5: 0.95, level 10: 0.93.

### Comparison, retrieval

```text
retrieval on ndcg: B = pr1f-core-minilm-on, A = 2026-12-22-pr1n-core-minilm-off

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 219   0.831   0.893   +0.062  [+0.039, +0.087]       35      6
category:
  near-duplicate                     30   0.421   0.587   +0.165  [+0.070, +0.270]       10      3
  server-purpose                     36   0.900   0.900   +0.000  [+0.000, +0.000]        0      0
  tool-capability                    36   0.701   0.930   +0.230  [+0.132, +0.319]       24      3
  tool-name                         117   0.954   0.957   +0.003  [+0.000, +0.009]        1      0
```

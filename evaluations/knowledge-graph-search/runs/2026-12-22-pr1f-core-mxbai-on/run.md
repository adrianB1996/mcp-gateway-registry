# 2026-12-22-pr1f-core-mxbai-on

## What and why

Written by run_baseline.py. Replace this line with what the run tests and why.

## Setup

| | |
|---|---|
| Date | 2026-12-22 |
| Code | `feat/brain-phase2-personal-memory` at `db8fa361`, with 16 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry:pr1-final, id sha256:e69342a705f2` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.9 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name pr1f-core-mxbai-on --arm mxbai-tooldocs-on --skip-tasks --skip-skills --date 2026-12-22 --compare-retrieval evaluations/knowledge-graph-search/runs/2026-12-22-pr1n-core-mxbai-off/retrieval.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.53 | 0.59 | 0.63 | 0.57 |
| server-purpose | 36 | 0.81 | 0.88 | 0.94 | 0.87 |
| tool-capability | 36 | 1.00 | 0.99 | 1.00 | 1.00 |
| tool-name | 117 | 0.96 | 0.96 | 0.96 | 0.96 |

Collision ladder top-1: level 1: 1.00, level 5: 0.97, level 10: 0.90.

### Comparison, retrieval

```text
retrieval on ndcg: B = pr1f-core-mxbai-on, A = 2026-12-22-pr1n-core-mxbai-off

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 219   0.830   0.900   +0.070  [+0.048, +0.094]       36      2
category:
  near-duplicate                     30   0.440   0.587   +0.146  [+0.054, +0.249]        9      2
  server-purpose                     36   0.884   0.884   +0.000  [+0.000, +0.000]        0      0
  tool-capability                    36   0.687   0.991   +0.304  [+0.238, +0.368]       27      0
  tool-name                         117   0.957   0.957   +0.000  [+0.000, +0.000]        0      0
```

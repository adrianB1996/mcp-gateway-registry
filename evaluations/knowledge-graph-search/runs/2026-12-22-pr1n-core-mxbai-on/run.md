# 2026-12-22-pr1n-core-mxbai-on

## What and why

Written by run_baseline.py. Replace this line with what the run tests and why.

## Setup

| | |
|---|---|
| Date | 2026-12-22 |
| Code | `feat/brain-phase2-personal-memory` at `db8fa361`, with 11 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry:pr1, id sha256:718e04332a2d` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 1.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name pr1n-core-mxbai-on --arm mxbai-tooldocs-on --skip-tasks --skip-skills --date 2026-12-22 --compare-retrieval evaluations/knowledge-graph-search/runs/2026-12-22-pr1n-core-mxbai-off/retrieval.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.50 | 0.58 | 0.63 | 0.56 |
| server-purpose | 36 | 0.81 | 0.88 | 0.94 | 0.87 |
| tool-capability | 36 | 0.97 | 0.97 | 0.99 | 0.99 |
| tool-name | 117 | 0.96 | 0.96 | 0.96 | 0.96 |

Collision ladder top-1: level 1: 1.00, level 5: 0.93, level 10: 0.85.

### Comparison, retrieval

```text
retrieval on ndcg: B = pr1n-core-mxbai-on, A = 2026-12-22-pr1n-core-mxbai-off

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 219   0.830   0.896   +0.066  [+0.046, +0.089]       36      2
category:
  near-duplicate                     30   0.440   0.579   +0.138  [+0.056, +0.227]        9      2
  server-purpose                     36   0.884   0.884   +0.000  [+0.000, +0.000]        0      0
  tool-capability                    36   0.687   0.974   +0.287  [+0.221, +0.351]       27      0
  tool-name                         117   0.957   0.957   +0.000  [+0.000, +0.000]        0      0
```

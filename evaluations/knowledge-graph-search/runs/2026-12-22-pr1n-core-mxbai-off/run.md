# 2026-12-22-pr1n-core-mxbai-off

## What and why

Written by run_baseline.py. Replace this line with what the run tests and why.

## Setup

| | |
|---|---|
| Date | 2026-12-22 |
| Code | `feat/brain-phase2-personal-memory` at `db8fa361`, with 10 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry:pr1, id sha256:718e04332a2d` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 1.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name pr1n-core-mxbai-off --arm mxbai-tooldocs-off --skip-tasks --skip-skills --date 2026-12-22
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.27 | 0.44 | 0.60 | 0.39 |
| server-purpose | 36 | 0.81 | 0.88 | 0.94 | 0.87 |
| tool-capability | 36 | 0.28 | 0.69 | 0.99 | 0.59 |
| tool-name | 117 | 0.96 | 0.96 | 0.96 | 0.96 |

Collision ladder top-1: level 1: 0.53, level 5: 0.53, level 10: 0.53.

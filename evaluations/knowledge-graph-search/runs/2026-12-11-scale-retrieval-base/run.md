# 2026-12-11-scale-retrieval-base

## What and why

Search before padding, for the look-alike scale test: arm B retrieval on the enterprise corpus as registered, brain off, no tasks. The paired baseline for [scale-retrieval-5000](../2026-12-11-scale-retrieval-5000/run.md).

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 145 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-retrieval-base --skip-load --skip-tasks --date 2026-12-11 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --arm B
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.80 | 0.89 | 0.97 | 0.87 |
| server-purpose | 36 | 0.72 | 0.89 | 1.00 | 0.85 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 36 | 0.92 | 0.95 | 1.00 | 0.95 |
| tool-name | 148 | 0.99 | 1.00 | 1.00 | 1.00 |

Collision ladder top-1: level 1: 1.00, level 5: 0.92, level 10: 0.88, level 25: 0.79.

# 2026-12-18-pr1-core-tooldocs-off

## What and why

PR 1 re-test, baseline side. Upstream main at 1c350957 (which adds exact-term ranking, #2184) plus the tool-level search change, built as its own image, with `SEARCH_TOOL_DOCUMENTS_ENABLED=false`: upstream's own search. Fresh test database, core corpus, skills not loaded. Paired with [pr1-core-tooldocs-on](../2026-12-18-pr1-core-tooldocs-on/run.md). Finding 71.

## Setup

| | |
|---|---|
| Date | 2026-12-18 |
| Code | `feat/brain-phase2-personal-memory` at `c5e76e9a`, with 6 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | unknown |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry:pr1, id sha256:07d8e0b1b85e` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.5 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name pr1-core-tooldocs-off --arm upstream-search --skip-tasks --skip-skills --date 2026-12-18
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.23 | 0.42 | 0.60 | 0.36 |
| server-purpose | 36 | 0.83 | 0.90 | 0.94 | 0.88 |
| tool-capability | 36 | 0.31 | 0.70 | 0.99 | 0.61 |
| tool-name | 117 | 0.95 | 0.95 | 0.96 | 0.95 |

Collision ladder top-1: level 1: 0.53, level 5: 0.53, level 10: 0.53.

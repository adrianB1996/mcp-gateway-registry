# 2026-12-18-pr1-core-tooldocs-on

## What and why

PR 1 re-test, change side. The same image as [pr1-core-tooldocs-off](../2026-12-18-pr1-core-tooldocs-off/run.md) with `SEARCH_TOOL_DOCUMENTS_ENABLED=true`, loaded into its own fresh test database, because tool documents are not written while the setting is off. Checks that tool-level search still beats upstream's search after upstream's exact-term ranking. Finding 71.

## Setup

| | |
|---|---|
| Date | 2026-12-18 |
| Code | `feat/brain-phase2-personal-memory` at `c5e76e9a`, with 7 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | unknown |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry:pr1, id sha256:07d8e0b1b85e` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.7 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name pr1-core-tooldocs-on --arm tool-level --skip-tasks --skip-skills --date 2026-12-18 --compare-retrieval evaluations/knowledge-graph-search/runs/2026-12-18-pr1-core-tooldocs-off/retrieval.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.53 | 0.59 | 0.63 | 0.57 |
| server-purpose | 36 | 0.83 | 0.90 | 0.94 | 0.88 |
| tool-capability | 36 | 0.89 | 0.94 | 1.00 | 0.93 |
| tool-name | 117 | 0.96 | 0.96 | 0.96 | 0.96 |

Collision ladder top-1: level 1: 1.00, level 5: 0.90, level 10: 0.82.

### Comparison, retrieval

```text
retrieval on ndcg: B = pr1-core-tooldocs-on, A = 2026-12-18-pr1-core-tooldocs-off

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 219   0.831   0.894   +0.063  [+0.041, +0.088]       35      4
category:
  near-duplicate                     30   0.421   0.587   +0.165  [+0.070, +0.270]        9      2
  server-purpose                     36   0.900   0.900   +0.000  [+0.000, +0.000]        0      0
  tool-capability                    36   0.701   0.939   +0.238  [+0.150, +0.318]       25      2
  tool-name                         117   0.954   0.957   +0.003  [+0.000, +0.009]        1      0
```

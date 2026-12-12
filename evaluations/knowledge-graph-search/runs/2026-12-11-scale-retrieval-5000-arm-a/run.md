# 2026-12-11-scale-retrieval-5000-arm-a

## What and why

Server-level search (arm A): `SEARCH_TOOL_DOCUMENTS_ENABLED=false` and the brain off, so the registry finds tools only through their server's search entry and ranks them by keyword overlap, as before Phase 1a. The agent uses the gateway's current `search_registry` tool, with `use_case`, as in the tool-level runs, so the two differ only in the per-tool search documents. Retrieval only, on the padded registry. The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`), reloaded for these runs; the security scan again switched off the same 265 padding servers, so the registry showed 2,886 tools, as in the tool-level runs. It pairs with [scale-retrieval-5000](../2026-12-11-scale-retrieval-5000/run.md) (tool-level) and [scale-retrieval-base-arm-a](../2026-12-11-scale-retrieval-base-arm-a/run.md) (unpadded).

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 157 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, step limit 25, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.9 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-retrieval-5000-arm-a --skip-load --skip-tasks --keep-padding --date 2026-12-11 --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --arm A
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.33 | 0.57 | 0.77 | 0.50 |
| server-purpose | 36 | 0.47 | 0.68 | 0.94 | 0.60 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 36 | 0.19 | 0.50 | 0.76 | 0.42 |
| tool-name | 148 | 0.84 | 0.92 | 0.98 | 0.90 |

Collision ladder top-1: level 1: 0.29, level 5: 0.29, level 10: 0.29, level 25: 0.27, level 50: 0.27.

# 2026-11-29-scale-1000-arm-b

## What and why

Arm B retrieval on the corpus padded to 1,007 tools, against [scale-1000-arm-a](../2026-11-29-scale-1000-arm-a/run.md). The load step built tool documents for the 105 filler servers too, and removed them with their servers afterwards.

Tool capability NDCG@10 rose from 0.64 to 0.90 (paired +0.255, interval +0.141 to +0.369; 20 lookups better, 2 worse), with top-1 0.85. Every other category is unchanged. Loading and searching took 2.1 minutes against 1.4 on arm A, the difference being the tool embeddings. See [finding 25](../../../../eval_docs/knowledge-graph-search/findings-log.md#25-per-tool-documents-fix-the-retrieval-gap-at-every-scale).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 12 uncommitted file changes |
| Corpus | 1000 tools, SHA-256 `1f56c81b6798...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 2.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-1000-arm-b --arm B --skip-tasks --corpus /tmp/brain-eval/corpus_1000.json --skill-base-url https://github.com/adrianB1996/mcp-gateway-registry/blob/main/tests/fixtures/brain_eval/skills --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-29-scale-1000-arm-a/retrieval.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| server-purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 33 | 0.85 | 0.90 | 0.94 | 0.88 |
| tool-name | 97 | 0.95 | 0.95 | 0.95 | 0.95 |

Collision ladder top-1: level 1: 0.95, level 5: 0.95, level 10: 0.88, level 25: 0.78, level 50: 0.75.

### Comparison, retrieval

```text
retrieval on ndcg: B = scale-1000-arm-b, A = 2026-11-29-scale-1000-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     196   0.891   0.936   +0.045  [+0.022, +0.069]       21      2
category:
  server-purpose         33   0.902   0.902   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability        33   0.640   0.895   +0.255  [+0.141, +0.369]       20      2
  tool-name              97   0.945   0.949   +0.004  [+0.000, +0.011]        1      0
```

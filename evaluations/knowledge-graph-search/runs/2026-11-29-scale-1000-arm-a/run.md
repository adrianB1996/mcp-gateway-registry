# 2026-11-29-scale-1000-arm-a

## What and why

Arm A retrieval on the corpus padded to 1,007 tools (105 filler servers added to the 22 core servers), on the merged local build. It is the baseline arm B's 1,000-tool retrieval is compared with. The corpus file is rebuilt with `build_corpus.py --scale 1000` and matches the SHA-256 in `manifest.json`; the path in the command is a local scratch directory.

Server purpose, skill and tool name lookups score the same as on the core corpus. Tool capability keeps top-1 at 0.33 while NDCG@10 falls from 0.68 to 0.64 and recall from 0.92 to 0.86: three lookups lose ground, none gain. The collision ladder can now go to levels 25 and 50, which score 0.47 and 0.45. Loading took 1.4 minutes and removing the filler servers 0.3. See [finding 24](../../../../eval_docs/knowledge-graph-search/findings-log.md#24-scale-barely-hurts-todays-search-on-this-corpus).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `8dedf848`, with 7 uncommitted file changes |
| Corpus | 1000 tools, SHA-256 `1f56c81b6798...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c29f571c1fe5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 1.4 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-1000-arm-a --skip-tasks --corpus C:/Users/rianb/AppData/Local/Temp/claude/cc6c40e48a29dde2/3c19c081-9d94-40b0-b016-2b1ad66652ff/scratchpad/brain-eval-padded/corpus_1000.json --skill-base-url https://github.com/adrianB1996/mcp-gateway-registry/blob/main/tests/fixtures/brain_eval/skills --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/retrieval.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| server-purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 33 | 0.33 | 0.64 | 0.86 | 0.57 |
| tool-name | 97 | 0.94 | 0.94 | 0.95 | 0.94 |

Collision ladder top-1: level 1: 0.50, level 5: 0.50, level 10: 0.50, level 25: 0.47, level 50: 0.45.

### Comparison, retrieval

```text
retrieval on ndcg: B = scale-1000-arm-a, A = 2026-11-29-arm-a-phase1-base
WARNING: The runs used different corpus files

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     196   0.899   0.891   -0.007  [-0.017, +0.000]        0      3
category:
  server-purpose         33   0.902   0.902   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability        33   0.684   0.640   -0.044  [-0.102, +0.000]        0      3
  tool-name              97   0.945   0.945   +0.000  [+0.000, +0.000]        0      0
```

# 2026-11-29-scale-10000-arm-a

## What and why

Arm A on the corpus padded to 10,007 tools (1,230 filler servers), on the merged local build: retrieval, and the 45-task quick check to see whether the agent does worse among ten thousand tools. These are arm B's 10,000-tool baselines. The corpus file is rebuilt with `build_corpus.py --scale 10000` and matches the SHA-256 in `manifest.json`.

Retrieval moves only in tool capability: NDCG@10 falls from 0.68 to 0.61 (paired difference -0.069, interval -0.146 to -0.005) and recall from 0.92 to 0.82, with top-1 unchanged at 0.33. The other categories are identical to the core corpus. Whole-task completion on the quick check is 0.67, the same as on the core corpus (two tasks better, two worse, within the rerun noise of [finding 22](../../../../eval_docs/knowledge-graph-search/findings-log.md#22-the-eval-reproduces-outcomes-not-paths)). Registering the filler servers and running the lookups took 12.6 minutes; removing them took 3.8. The filler servers are on topics the core queries do not touch, so this tests off-topic noise and generic name collisions rather than same-domain near-duplicates; see [finding 24](../../../../eval_docs/knowledge-graph-search/findings-log.md#24-scale-barely-hurts-todays-search-on-this-corpus).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `8dedf848`, with 8 uncommitted file changes |
| Corpus | 10000 tools, SHA-256 `d22746dd16ed...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 5 |
| Image, registry | `brain-eval-registry, id sha256:c29f571c1fe5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 12.6 min, tasks 13.5 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-10000-arm-a --every 5 --corpus C:/Users/rianb/AppData/Local/Temp/claude/cc6c40e48a29dde2/3c19c081-9d94-40b0-b016-2b1ad66652ff/scratchpad/brain-eval-padded/corpus_10000.json --skill-base-url https://github.com/adrianB1996/mcp-gateway-registry/blob/main/tests/fixtures/brain_eval/skills --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/retrieval.json --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-merged/tasks.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| server-purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 33 | 0.33 | 0.61 | 0.82 | 0.55 |
| tool-name | 97 | 0.94 | 0.94 | 0.95 | 0.94 |

Collision ladder top-1: level 1: 0.50, level 5: 0.50, level 10: 0.50, level 25: 0.47, level 50: 0.47.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 45 task runs, 1 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 45 | 0.67 |
| Split hidden | 24 | 0.67 |
| Split tuning | 21 | 0.67 |
| 1 expected tools | 25 | 0.88 |
| 2 expected tools | 12 | 0.58 |
| 3 expected tools | 8 | 0.12 |
| Group amer | 3 | 1.00 |
| Group emea | 4 | 0.50 |

### Comparison, retrieval

```text
retrieval on ndcg: B = scale-10000-arm-a, A = 2026-11-29-arm-a-phase1-base
WARNING: The runs used different corpus files

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     196   0.899   0.887   -0.012  [-0.026, -0.001]        1      4
category:
  server-purpose         33   0.902   0.902   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability        33   0.684   0.615   -0.069  [-0.146, -0.005]        1      4
  tool-name              97   0.945   0.945   +0.000  [+0.000, +0.000]        0      0
```

### Comparison, tasks

```text
tasks on completed: B = scale-10000-arm-a, A = 2026-11-29-quick-repro-merged
WARNING: The runs used different corpus files

slice                     n       A       B    B - A  95% interval       B wins A wins
all                      45   0.667   0.667   +0.000  [-0.089, +0.089]        2      2
expected tools:
  1                      25   0.840   0.880   +0.040  [+0.000, +0.120]        1      0
  2                      12   0.667   0.583   -0.083  [-0.333, +0.167]        1      2
  3                       8   0.125   0.125   +0.000  [+0.000, +0.000]        0      0
split:
  hidden                 24   0.625   0.667   +0.042  [+0.000, +0.125]        1      0
  tuning                 21   0.714   0.667   -0.048  [-0.191, +0.095]        1      2
```

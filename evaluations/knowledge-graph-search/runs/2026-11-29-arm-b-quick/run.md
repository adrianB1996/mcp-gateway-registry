# 2026-11-29-arm-b-quick

## What and why

Arm B, first look: Phase 1a, per-tool search documents (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`), on the same merged local build as arm A with only the registry image rebuilt. Each model-visible tool is indexed as its own document, embedded with its server's name, description and tags, and tools are ranked by their own vector and keyword score with the same result budget as before. Retrieval on the core corpus, and the 45-task quick check, against [arm-a-phase1-base](../2026-11-29-arm-a-phase1-base/run.md) and [quick-repro-merged](../2026-11-29-quick-repro-merged/run.md). The code was not yet committed; the registry image id above identifies it.

Tool capability lookups, the gap Phase 1 targets, moved from top-1 0.33 to 0.85 and NDCG@10 from 0.68 to 0.90 (paired +0.214, interval +0.122 to +0.301; 20 lookups better, 2 worse). The collision ladder rose from 0.50 to 0.95 at level 1 and 0.78 at level 10. Server purpose and skill lookups are identical, as the design intends, and tool name lookups gained one. The quick check completed 0.71 against 0.67 (interval -0.07 to +0.18), so 45 tasks cannot tell; the full run decides. Five tasks hit the agent's 25-step limit, against two on arm A; none was a model load failure (the warm-up loaded the model on its first attempt).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 10 uncommitted file changes |
| Corpus | core, SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, context tokens 8192, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 5 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.7 min, tasks 14.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name arm-b-quick --arm B --every 5 --skill-base-url https://github.com/adrianB1996/mcp-gateway-registry/blob/main/tests/fixtures/brain_eval/skills --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/retrieval.json --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-merged/tasks.json
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| server-purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| tool-name | 97 | 0.95 | 0.95 | 0.95 | 0.95 |

Collision ladder top-1: level 1: 0.95, level 5: 0.82, level 10: 0.78.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 45 task runs, 5 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 45 | 0.71 |
| Split hidden | 24 | 0.62 |
| Split tuning | 21 | 0.81 |
| 1 expected tools | 25 | 0.92 |
| 2 expected tools | 12 | 0.67 |
| 3 expected tools | 8 | 0.12 |
| Group amer | 3 | 0.67 |
| Group emea | 4 | 0.75 |

### Comparison, retrieval

```text
retrieval on ndcg: B = arm-b-quick, A = 2026-11-29-arm-a-phase1-base

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     196   0.899   0.937   +0.038  [+0.020, +0.058]       21      2
category:
  server-purpose         33   0.902   0.902   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability        33   0.684   0.898   +0.214  [+0.122, +0.301]       20      2
  tool-name              97   0.945   0.949   +0.004  [+0.000, +0.011]        1      0
```

### Comparison, tasks

```text
tasks on completed: B = arm-b-quick, A = 2026-11-29-quick-repro-merged

slice                     n       A       B    B - A  95% interval       B wins A wins
all                      45   0.667   0.711   +0.044  [-0.067, +0.178]        5      3
expected tools:
  1                      25   0.840   0.920   +0.080  [-0.080, +0.240]        3      1
  2                      12   0.667   0.667   +0.000  [-0.333, +0.333]        2      2
  3                       8   0.125   0.125   +0.000  [+0.000, +0.000]        0      0
split:
  hidden                 24   0.625   0.625   +0.000  [-0.167, +0.167]        2      2
  tuning                 21   0.714   0.809   +0.095  [-0.095, +0.286]        3      1
```

# 2026-12-05-lc-arm-b-2

## What and why

Learning-curve test ([finding 43](../../../../eval_docs/knowledge-graph-search/findings-log.md#43-phase-2s-test-measured-completion-once-and-could-not-see-whether-memory-was-used)), set before the runs in the design's Eval section. Three rounds over the same goals, each round with a new phrasing; round 3 adds 21 held-out goal variants (19 goals) that no round showed before. 204 tasks, `gemma4:12b` at a 512-token prompt batch ([finding 44](../../../../eval_docs/knowledge-graph-search/findings-log.md#44-gemma412b-fits-the-12-gb-gpu-and-matches-nemotron-at-half-the-time-per-task)), generic gateway client, three eval callers taking turns. Arm B: Phase 1a search, brain off (`BRAIN_ENABLED=false`). Arms B and C ran alternately, three runs each, so drift in machine speed falls on both. The verdict is in [finding 45](../../../../eval_docs/knowledge-graph-search/findings-log.md#45-memory-helps-repeated-goals-a-little-by-round-3-but-misses-the-learning-curve-bar).

Completion 0.623, clean 0.623; repeated goals 0.59, 0.62 and 0.66, held-out 0.62. 15 tasks hit an error or limit. 53.4 minutes.

## Setup

| | |
|---|---|
| Date | 2026-12-05 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 25 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 53.4 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-arm-b-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-05 --arm B
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 15 hit an error or limit.

Clean completion 0.62: completed with no call to a tool that changes something unless the task expects it. 11 unrequested writes in 11 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.62 |
| Split hidden | 124 | 0.58 |
| Split tuning | 80 | 0.69 |
| 1 expected tools | 112 | 0.84 |
| 2 expected tools | 59 | 0.46 |
| 3 expected tools | 33 | 0.18 |
| Group amer | 14 | 0.43 |
| Group emea | 14 | 0.57 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.59 | 0.59 | 5.4 | 4.5 | 1.20 | 3.08 | 1.10 | 0.00 | 0.08 | 9.1 | 10694 | 0.00 | - | 0.21 |
| round 2, repeated | 61 | 0.62 | 0.62 | 5.1 | 4.8 | 1.20 | 2.62 | 0.48 | 0.18 | 0.05 | 8.9 | 10744 | 0.00 | - | 0.20 |
| round 3, repeated | 61 | 0.66 | 0.66 | 4.7 | 4.7 | 1.16 | 2.44 | 0.56 | 0.00 | 0.03 | 8.4 | 10485 | 0.00 | - | 0.20 |
| round 3, held-out | 21 | 0.62 | 0.62 | 4.2 | 4.4 | 1.14 | 2.00 | 0.81 | 0.00 | 0.05 | 8.8 | 10294 | 0.00 | - | 0.20 |

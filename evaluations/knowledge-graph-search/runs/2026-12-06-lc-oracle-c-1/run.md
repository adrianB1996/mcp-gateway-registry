# 2026-12-06-lc-oracle-c-1

## What and why

Ceiling test for memory's feedback ([finding 45](../../../../eval_docs/knowledge-graph-search/findings-log.md#45-memory-helps-repeated-goals-a-little-by-round-3-but-misses-the-learning-curve-bar)). The learning-curve test of finding 45, unchanged (three rounds, 204 tasks, `gemma4:12b` at a 512-token prompt batch, generic gateway client, three eval callers), on arm C, with `--oracle-feedback`: after each learning pass, every search a caller made during a task the scorer had not cleanly completed is set to `failed`, so memory recalls only tools from tasks that went right. No real gateway knows that, so the result is the most any feedback signal could give. Compared with finding 45's three arm B and three arm C runs; the verdict is in [finding 46](../../../../eval_docs/knowledge-graph-search/findings-log.md#46-even-perfect-outcome-feedback-does-not-lift-memory-past-the-bar).

Completion 0.676, clean 0.676; repeated goals 0.67, 0.69 and 0.67, held-out 0.67. Feedback marked 22 searches failed after round 1 (20 wrong tasks) and 17 after round 2 (19). Memory added tools to 35% of round 2 searches and 57% of round 3's. 14 tasks hit an error or limit. 54.6 minutes.

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 32 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 54.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-oracle-c-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --arm C --memory --oracle-feedback
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 14 hit an error or limit.

Clean completion 0.68: completed with no call to a tool that changes something unless the task expects it. 7 unrequested writes in 7 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.68 |
| Split hidden | 124 | 0.62 |
| Split tuning | 80 | 0.76 |
| 1 expected tools | 112 | 0.88 |
| 2 expected tools | 59 | 0.49 |
| 3 expected tools | 33 | 0.33 |
| Group amer | 14 | 0.50 |
| Group emea | 14 | 0.64 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.67 | 0.67 | 5.1 | 4.5 | 1.20 | 2.87 | 0.89 | 0.00 | 0.05 | 8.5 | 10807 | 0.00 | - | 0.22 |
| round 2, repeated | 61 | 0.69 | 0.69 | 5.1 | 4.9 | 1.21 | 2.62 | 0.61 | 0.20 | 0.03 | 9.0 | 11235 | 0.35 | 0.92 | 0.22 |
| round 3, repeated | 61 | 0.67 | 0.67 | 4.9 | 4.4 | 1.13 | 2.61 | 0.69 | 0.00 | 0.02 | 8.7 | 10458 | 0.57 | 0.90 | 0.22 |
| round 3, held-out | 21 | 0.67 | 0.67 | 4.7 | 5.1 | 1.24 | 2.38 | 0.57 | 0.00 | 0.05 | 9.4 | 10977 | 0.19 | 0.40 | 0.23 |

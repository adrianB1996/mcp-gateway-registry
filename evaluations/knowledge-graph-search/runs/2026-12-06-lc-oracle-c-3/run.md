# 2026-12-06-lc-oracle-c-3

## What and why

Ceiling test for memory's feedback ([finding 45](../../../../eval_docs/knowledge-graph-search/findings-log.md#45-memory-helps-repeated-goals-a-little-by-round-3-but-misses-the-learning-curve-bar)). The learning-curve test of finding 45, unchanged (three rounds, 204 tasks, `gemma4:12b` at a 512-token prompt batch, generic gateway client, three eval callers), on arm C, with `--oracle-feedback`: after each learning pass, every search a caller made during a task the scorer had not cleanly completed is set to `failed`, so memory recalls only tools from tasks that went right. No real gateway knows that, so the result is the most any feedback signal could give. Compared with finding 45's three arm B and three arm C runs; the verdict is in [finding 46](../../../../eval_docs/knowledge-graph-search/findings-log.md#46-even-perfect-outcome-feedback-does-not-lift-memory-past-the-bar).

Completion 0.642, clean 0.642; repeated goals 0.61, 0.66 and 0.67, held-out 0.62. Feedback marked 29 searches failed after round 1 (24 wrong tasks) and 23 after round 2 (21). Memory added tools to 33% of round 2 searches and 54% of round 3's. 16 tasks hit an error or limit. The held-out refund task looped on the EMEA refund tool for 11 calls with nothing added by memory. 54.8 minutes.

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 34 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 54.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-oracle-c-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --arm C --memory --oracle-feedback
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 16 hit an error or limit.

Clean completion 0.64: completed with no call to a tool that changes something unless the task expects it. 19 unrequested writes in 9 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.64 |
| Split hidden | 124 | 0.60 |
| Split tuning | 80 | 0.70 |
| 1 expected tools | 112 | 0.87 |
| 2 expected tools | 59 | 0.44 |
| 3 expected tools | 33 | 0.24 |
| Group amer | 14 | 0.57 |
| Group emea | 14 | 0.79 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.61 | 0.61 | 5.2 | 4.4 | 1.18 | 2.95 | 0.93 | 0.02 | 0.07 | 8.8 | 10839 | 0.00 | - | 0.22 |
| round 2, repeated | 61 | 0.66 | 0.66 | 5.4 | 5.0 | 1.15 | 2.97 | 0.72 | 0.18 | 0.05 | 8.8 | 10746 | 0.33 | 0.91 | 0.22 |
| round 3, repeated | 61 | 0.67 | 0.67 | 4.8 | 4.5 | 1.10 | 2.59 | 0.59 | 0.00 | 0.02 | 9.1 | 10173 | 0.54 | 0.83 | 0.22 |
| round 3, held-out | 21 | 0.62 | 0.62 | 4.8 | 4.5 | 1.14 | 2.52 | 1.05 | 0.00 | 0.52 | 9.4 | 10384 | 0.17 | 0.50 | 0.22 |

# 2026-12-08-flows-ordered-plain-arm-c-3

## What and why

[Finding 57](../../../../eval_docs/knowledge-graph-search/findings-log.md#57-memory-as-ordered-flows-lifts-round-3-further-but-adds-unrequested-writes) changed two things at once: `worked_before` as ordered flows (`BRAIN_MAX_FLOWS=2`) and a sentence in the search tool's description asking the agent not to stop before the last step the request needs. Round 3 completion rose, and so did unrequested writes. This run keeps the ordered flows and removes the sentence, so the description is the one the pooled runs (flows-arm-c-1 to -3) used. Everything else is as in flows-ordered-arm-c-1 to -3 (long-flow corpus, step limit 60, memory matched on `use_case`, cleared at the start of each run). This is run 3 of 3.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use, failed the registry's security scan and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

Three runs each, each task's mean completion paired, against [flows-arm-c-1](../2026-12-06-flows-arm-c-1/run.md) to -3 (pooled memory, old description) and [flows-ordered-arm-c-1](../2026-12-08-flows-ordered-arm-c-1/run.md) to -3 (ordered flows with the instruction):

| Slice | n | Pooled | Ordered + instruction | Ordered, no instruction | vs pooled | vs ordered + instruction |
|---|---|---|---|---|---|---|
| All | 60 | 0.367 | 0.428 | 0.311 | -0.056 (-0.139 to +0.022) | -0.117 (-0.217 to -0.022) |
| All, clean completion | 60 | 0.367 | 0.417 | 0.306 | -0.061 (-0.144 to +0.017) | -0.111 (-0.206 to -0.017) |
| Round 1, repeated (memory still empty) | 18 | 0.315 | 0.370 | 0.204 | -0.111 (-0.278 to +0.037) | -0.167 (-0.352 to +0.000) |
| Round 2, repeated | 18 | 0.389 | 0.370 | 0.389 | +0.000 (-0.148 to +0.148) | +0.018 (-0.185 to +0.204) |
| Round 3, repeated | 18 | 0.426 | 0.593 | 0.370 | -0.056 (-0.222 to +0.093) | -0.222 (-0.389 to -0.056) |
| Round 3, held-out | 6 | 0.278 | 0.278 | 0.222 | -0.056 (-0.167 to +0.000) | -0.056 (-0.167 to +0.000) |

Unrequested writes per task: 0.122 pooled, 0.189 with the instruction, 0.144 without (round 2: 0.074, 0.259, 0.167). In rounds 2 and 3 on repeated goals, 13 writes (4 `closeboard/complete_close_task`), of which memory had offered 4. Memory offered the whole flow on 37 of 108 later task runs (48 in both earlier batches); completion on those 0.62 (0.67 pooled, 0.73 with the instruction). Missed expected tools in rounds 2 and 3: 109 (119 pooled, 100 with the instruction). Round 3 repeated: 8.5 steps, 14.5 s median. Round 3 repeated by run: 0.28, 0.33 and 0.50.

The verdict is in [finding 58](../../../../eval_docs/knowledge-graph-search/findings-log.md#58-ordering-alone-adds-nothing-the-gain-in-finding-57-came-with-the-instruction).

## Setup

| | |
|---|---|
| Date | 2026-12-08 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 96 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:d07f4e7094e9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:07d2633bea46` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 20.7 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-ordered-plain-arm-c-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-08 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.33: completed with no call to a tool that changes something unless the task expects it. 11 unrequested writes in 6 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.33 |
| Split hidden | 36 | 0.39 |
| Split tuning | 24 | 0.25 |
| 4 expected tools | 27 | 0.56 |
| 5 expected tools | 27 | 0.15 |
| 6 expected tools | 6 | 0.17 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.17 | 0.17 | 12.8 | 8.3 | 1.44 | 10.17 | 3.89 | 0.06 | 0.28 | 15.8 | 14983 | 0.00 | - | 0.24 |
| round 2, repeated | 18 | 0.39 | 0.39 | 8.4 | 9.7 | 1.33 | 5.94 | 0.56 | 0.06 | 0.28 | 15.5 | 12591 | 1.00 | 0.83 | 0.25 |
| round 3, repeated | 18 | 0.50 | 0.50 | 7.9 | 8.8 | 1.78 | 5.17 | 0.39 | 0.06 | 0.06 | 14.6 | 14870 | 0.88 | 0.89 | 0.25 |
| round 3, held-out | 6 | 0.17 | 0.17 | 7.3 | 8.0 | 2.17 | 4.00 | 0.33 | 0.00 | 0.00 | 17.1 | 18738 | 0.31 | 0.75 | 0.24 |

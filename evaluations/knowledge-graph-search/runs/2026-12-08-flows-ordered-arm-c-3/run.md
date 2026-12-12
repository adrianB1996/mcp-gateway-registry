# 2026-12-08-flows-ordered-arm-c-3

## What and why

[Finding 54](../../../../eval_docs/knowledge-graph-search/findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third) found that memory offered the whole long flow on most later tasks, yet the agent still skipped late steps. This run tests memory as ordered flows: `BRAIN_MAX_FLOWS=2`, so `worked_before` holds up to two entries, each one matching past task's tools in the order called, the closest first, and the search tool's description says an entry can be an earlier task's steps in order and asks the agent not to stop before the last step the request needs. Everything else is as in flows-arm-c-1 to -3 (long-flow corpus, step limit 60, memory matched on `use_case`, cleared at the start of each run). This is run 3 of 3; arm B was not rerun, so the new description is compared only against the earlier memory runs.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use, failed the registry's security scan and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

Three runs each, against [flows-arm-c-1](../2026-12-06-flows-arm-c-1/run.md) to -3 (pooled memory), each task's mean completion paired:

| Slice | n | Pooled memory | Ordered flows | Difference |
|---|---|---|---|---|
| All | 60 | 0.367 | 0.428 | +0.061 (-0.011 to +0.139) |
| All, clean completion | 60 | 0.367 | 0.417 | +0.050 (-0.022 to +0.122) |
| Round 1, repeated (memory still empty) | 18 | 0.315 | 0.370 | +0.056 (-0.056 to +0.185) |
| Round 2, repeated | 18 | 0.389 | 0.370 | -0.018 (-0.167 to +0.130) |
| Round 3, repeated | 18 | 0.426 | 0.593 | +0.167 (+0.037 to +0.315) |
| Round 3, held-out | 6 | 0.278 | 0.278 | +0.000 (-0.167 to +0.167) |
| Lead, round 1 to round 3 | 18 | 0.056 | 0.167 | +0.111 (-0.074 to +0.315) |

Unrequested writes 0.122 to 0.189 per task (round 2: 0.074 to 0.259; 8 of the 34 are `closeboard/complete_close_task` in round 2, and memory had offered 6 of the 34). Round 3 repeated: steps 8.5 to 8.6, calls 5.83 to 6.02, median time 15.1 s to 15.3 s. Where memory offered the whole flow (48 task runs in rounds 2 and 3 in both), completion 0.67 to 0.73. Missed expected tools in rounds 2 and 3: 119 to 100. Empty answers after a dropped call: 16 to 14; without them, completion 0.402 to 0.464. The verdict is in [finding 57](../../../../eval_docs/knowledge-graph-search/findings-log.md#57-memory-as-ordered-flows-lifts-round-3-further-but-adds-unrequested-writes).

## Setup

| | |
|---|---|
| Date | 2026-12-08 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 90 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:d07f4e7094e9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:d08c6b07fead` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 21.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-ordered-arm-c-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-08 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.40: completed with no call to a tool that changes something unless the task expects it. 14 unrequested writes in 10 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.42 |
| Split hidden | 36 | 0.39 |
| Split tuning | 24 | 0.46 |
| 4 expected tools | 27 | 0.70 |
| 5 expected tools | 27 | 0.19 |
| 6 expected tools | 6 | 0.17 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.39 | 0.39 | 12.0 | 9.9 | 1.56 | 9.06 | 2.11 | 0.00 | 0.28 | 17.2 | 15140 | 0.00 | - | 0.25 |
| round 2, repeated | 18 | 0.39 | 0.33 | 9.3 | 9.4 | 1.39 | 6.72 | 0.44 | 0.00 | 0.33 | 15.8 | 14140 | 0.96 | 0.83 | 0.25 |
| round 3, repeated | 18 | 0.50 | 0.50 | 8.6 | 8.0 | 1.50 | 6.11 | 0.22 | 0.00 | 0.06 | 14.6 | 13916 | 0.85 | 0.96 | 0.25 |
| round 3, held-out | 6 | 0.33 | 0.33 | 7.0 | 8.0 | 1.83 | 4.17 | 0.50 | 0.00 | 0.33 | 16.7 | 16206 | 0.27 | 1.00 | 0.24 |

# 2026-12-08-flows-ordered-arm-c-2

## What and why

[Finding 54](../../../../eval_docs/knowledge-graph-search/findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third) found that memory offered the whole long flow on most later tasks, yet the agent still skipped late steps. This run tests memory as ordered flows: `BRAIN_MAX_FLOWS=2`, so `worked_before` holds up to two entries, each one matching past task's tools in the order called, the closest first, and the search tool's description says an entry can be an earlier task's steps in order and asks the agent not to stop before the last step the request needs. Everything else is as in flows-arm-c-1 to -3 (long-flow corpus, step limit 60, memory matched on `use_case`, cleared at the start of each run). This is run 2 of 3; arm B was not rerun, so the new description is compared only against the earlier memory runs.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use, failed the registry's security scan and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

The verdict is in [finding 57](../../../../eval_docs/knowledge-graph-search/findings-log.md#57-memory-as-ordered-flows-lifts-round-3-further-but-adds-unrequested-writes); the three-run table is on [flows-ordered-arm-c-3](../2026-12-08-flows-ordered-arm-c-3/run.md).

## Setup

| | |
|---|---|
| Date | 2026-12-08 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 89 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:d07f4e7094e9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:d08c6b07fead` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 21.2 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-ordered-arm-c-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-08 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.52: completed with no call to a tool that changes something unless the task expects it. 8 unrequested writes in 7 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.52 |
| Split hidden | 36 | 0.50 |
| Split tuning | 24 | 0.54 |
| 4 expected tools | 27 | 0.70 |
| 5 expected tools | 27 | 0.41 |
| 6 expected tools | 6 | 0.17 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.39 | 0.39 | 13.4 | 9.1 | 1.67 | 10.33 | 3.50 | 0.11 | 0.22 | 18.7 | 16669 | 0.00 | - | 0.24 |
| round 2, repeated | 18 | 0.50 | 0.50 | 8.1 | 9.2 | 1.44 | 5.28 | 0.22 | 0.06 | 0.11 | 15.0 | 13581 | 0.88 | 0.83 | 0.25 |
| round 3, repeated | 18 | 0.72 | 0.72 | 7.9 | 8.2 | 1.67 | 5.22 | 0.22 | 0.11 | 0.11 | 15.3 | 15087 | 0.93 | 0.96 | 0.25 |
| round 3, held-out | 6 | 0.33 | 0.33 | 6.8 | 7.0 | 1.83 | 4.00 | 0.50 | 0.00 | 0.00 | 16.7 | 17822 | 0.36 | 1.00 | 0.24 |

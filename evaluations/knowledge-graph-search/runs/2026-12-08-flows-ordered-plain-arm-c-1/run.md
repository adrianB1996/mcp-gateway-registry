# 2026-12-08-flows-ordered-plain-arm-c-1

## What and why

[Finding 57](../../../../eval_docs/knowledge-graph-search/findings-log.md#57-memory-as-ordered-flows-lifts-round-3-further-but-adds-unrequested-writes) changed two things at once: `worked_before` as ordered flows (`BRAIN_MAX_FLOWS=2`) and a sentence in the search tool's description asking the agent not to stop before the last step the request needs. Round 3 completion rose, and so did unrequested writes. This run keeps the ordered flows and removes the sentence, so the description is the one the pooled runs (flows-arm-c-1 to -3) used. Everything else is as in flows-ordered-arm-c-1 to -3 (long-flow corpus, step limit 60, memory matched on `use_case`, cleared at the start of each run). This is run 1 of 3.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use, failed the registry's security scan and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

The verdict is in [finding 58](../../../../eval_docs/knowledge-graph-search/findings-log.md#58-ordering-alone-adds-nothing-the-gain-in-finding-57-came-with-the-instruction); the three-run table is on [flows-ordered-plain-arm-c-3](../2026-12-08-flows-ordered-plain-arm-c-3/run.md).

## Setup

| | |
|---|---|
| Date | 2026-12-08 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 92 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:d07f4e7094e9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:07d2633bea46` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 21.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-ordered-plain-arm-c-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-08 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.25: completed with no call to a tool that changes something unless the task expects it. 7 unrequested writes in 6 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.27 |
| Split hidden | 36 | 0.28 |
| Split tuning | 24 | 0.25 |
| 4 expected tools | 27 | 0.56 |
| 5 expected tools | 27 | 0.00 |
| 6 expected tools | 6 | 0.17 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.17 | 0.17 | 12.8 | 8.3 | 1.56 | 9.89 | 1.94 | 0.11 | 0.17 | 17.6 | 15211 | 0.00 | - | 0.24 |
| round 2, repeated | 18 | 0.39 | 0.39 | 7.6 | 7.7 | 1.28 | 5.11 | 0.44 | 0.06 | 0.11 | 13.9 | 12319 | 0.87 | 0.80 | 0.25 |
| round 3, repeated | 18 | 0.28 | 0.22 | 10.1 | 8.4 | 1.67 | 7.44 | 1.72 | 0.06 | 0.11 | 14.7 | 14769 | 0.90 | 0.89 | 0.26 |
| round 3, held-out | 6 | 0.17 | 0.17 | 7.8 | 8.0 | 2.33 | 3.83 | 0.17 | 0.17 | 0.00 | 18.1 | 19730 | 0.14 | 0.50 | 0.24 |

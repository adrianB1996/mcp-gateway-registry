# 2026-12-10-flows-sentence-arm-c-1

## What and why

[Finding 58](../../../../eval_docs/knowledge-graph-search/findings-log.md#58-ordering-alone-adds-nothing-the-gain-in-finding-57-came-with-the-instruction) traced finding 57's round 3 gain to a sentence in the search tool's description, not to ordering. This run tests a rewording of that sentence written for pooled `worked_before` entries: "If it is the same kind of task, check each listed tool against the user's request, use the ones the request needs, and do not stop before the last step the request asks for." The tool's description has it whether or not the brain is on, so arm B shows what the sentence does without memory. This run has pooled memory matched on `use_case` (`BRAIN_MAX_FLOWS` unset), cleared at the start of each run; everything else is as in flows-arm-b and flows-arm-c (long-flow corpus, step limit 60, gateway client). This is run 1 of 3.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use, failed the registry's security scan and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

The verdict is in [finding 59](../../../../eval_docs/knowledge-graph-search/findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off); the three-run table is on [flows-sentence-arm-c-3](../2026-12-10-flows-sentence-arm-c-3/run.md).

## Setup

| | |
|---|---|
| Date | 2026-12-10 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 109 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:d07f4e7094e9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:1371d3e8243b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 20.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-sentence-arm-c-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-10 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.38: completed with no call to a tool that changes something unless the task expects it. 9 unrequested writes in 8 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.38 |
| Split hidden | 36 | 0.50 |
| Split tuning | 24 | 0.21 |
| 4 expected tools | 27 | 0.56 |
| 5 expected tools | 27 | 0.26 |
| 6 expected tools | 6 | 0.17 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.22 | 0.22 | 11.6 | 9.5 | 1.44 | 8.78 | 2.17 | 0.11 | 0.33 | 16.1 | 14591 | 0.00 | - | 0.26 |
| round 2, repeated | 18 | 0.33 | 0.33 | 8.9 | 8.8 | 1.28 | 6.56 | 0.22 | 0.00 | 0.11 | 15.5 | 12604 | 0.91 | 0.81 | 0.26 |
| round 3, repeated | 18 | 0.61 | 0.61 | 7.5 | 8.0 | 1.50 | 5.11 | 0.17 | 0.00 | 0.06 | 14.7 | 13194 | 0.89 | 0.92 | 0.26 |
| round 3, held-out | 6 | 0.33 | 0.33 | 11.8 | 8.0 | 2.00 | 8.50 | 4.83 | 0.00 | 0.00 | 19.9 | 20984 | 0.17 | 0.50 | 0.25 |

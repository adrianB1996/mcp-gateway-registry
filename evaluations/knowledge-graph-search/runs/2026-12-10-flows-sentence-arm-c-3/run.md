# 2026-12-10-flows-sentence-arm-c-3

## What and why

[Finding 58](../../../../eval_docs/knowledge-graph-search/findings-log.md#58-ordering-alone-adds-nothing-the-gain-in-finding-57-came-with-the-instruction) traced finding 57's round 3 gain to a sentence in the search tool's description, not to ordering. This run tests a rewording of that sentence written for pooled `worked_before` entries: "If it is the same kind of task, check each listed tool against the user's request, use the ones the request needs, and do not stop before the last step the request asks for." The tool's description has it whether or not the brain is on, so arm B shows what the sentence does without memory. This run has pooled memory matched on `use_case` (`BRAIN_MAX_FLOWS` unset), cleared at the start of each run; everything else is as in flows-arm-b and flows-arm-c (long-flow corpus, step limit 60, gateway client). This is run 3 of 3.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use, failed the registry's security scan and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

Three runs each, each task's mean completion paired. Old description: [flows-arm-b-1](../2026-12-06-flows-arm-b-1/run.md) to -3 (brain off) and [flows-arm-c-1](../2026-12-06-flows-arm-c-1/run.md) to -3 (pooled memory). New description: flows-sentence-arm-b-1 to -3 and flows-sentence-arm-c-1 to -3.

| Slice | n | B old | B new | C old | C new | B: new vs old | C: new vs old | New: C vs B |
|---|---|---|---|---|---|---|---|---|
| All | 60 | 0.206 | 0.239 | 0.367 | 0.406 | +0.033 (-0.028 to +0.106) | +0.039 (-0.039 to +0.122) | +0.167 (+0.078 to +0.261) |
| All, clean completion | 60 | 0.194 | 0.239 | 0.367 | 0.394 | +0.044 (-0.017 to +0.117) | +0.028 (-0.050 to +0.111) | +0.156 (+0.067 to +0.250) |
| Round 1, repeated (memory still empty) | 18 | 0.278 | 0.241 | 0.315 | 0.259 | -0.037 (-0.130 to +0.074) | -0.056 (-0.185 to +0.074) | +0.018 (-0.056 to +0.093) |
| Round 2, repeated | 18 | 0.185 | 0.204 | 0.389 | 0.389 | +0.018 (-0.093 to +0.167) | +0.000 (-0.148 to +0.130) | +0.185 (-0.018 to +0.407) |
| Round 3, repeated | 18 | 0.167 | 0.278 | 0.426 | 0.611 | +0.111 (-0.018 to +0.259) | +0.185 (+0.018 to +0.352) | +0.333 (+0.167 to +0.518) |
| Round 3, held-out | 6 | 0.167 | 0.222 | 0.278 | 0.278 | +0.056 (+0.000 to +0.167) | +0.000 (-0.167 to +0.167) | +0.056 (+0.000 to +0.167) |

Unrequested writes per task: B old 0.244, B new 0.189, C old 0.122, C new 0.194 (ordered flows with finding 57's sentence: 0.189). In rounds 2 and 3 on repeated goals: B new 14, C new 17, of which memory had offered 7 (9 `closeboard/complete_close_task`). Memory offered the whole flow on 48 of 108 later task runs, as before; completion on those 0.79 (0.67 with the old description). Missed expected tools in rounds 2 and 3: 73 (119 with the old description). Round 3 repeated: 7.6 steps (B new 10.3), 15.2 s median. Round 3 repeated by run: 0.61, 0.61 and 0.61.

The verdict is in [finding 59](../../../../eval_docs/knowledge-graph-search/findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off).

## Setup

| | |
|---|---|
| Date | 2026-12-10 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 113 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:d07f4e7094e9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:1371d3e8243b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 19.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-sentence-arm-c-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-10 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.40: completed with no call to a tool that changes something unless the task expects it. 14 unrequested writes in 10 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.42 |
| Split hidden | 36 | 0.47 |
| Split tuning | 24 | 0.33 |
| 4 expected tools | 27 | 0.63 |
| 5 expected tools | 27 | 0.26 |
| 6 expected tools | 6 | 0.17 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.28 | 0.28 | 10.7 | 9.0 | 1.50 | 7.56 | 0.56 | 0.28 | 0.39 | 16.7 | 14680 | 0.00 | - | 0.26 |
| round 2, repeated | 18 | 0.39 | 0.33 | 8.0 | 9.7 | 1.17 | 5.72 | 0.44 | 0.00 | 0.33 | 14.5 | 11600 | 1.00 | 0.90 | 0.25 |
| round 3, repeated | 18 | 0.61 | 0.61 | 7.5 | 8.1 | 1.67 | 4.83 | 0.11 | 0.06 | 0.06 | 14.5 | 14160 | 0.87 | 0.96 | 0.25 |
| round 3, held-out | 6 | 0.33 | 0.33 | 7.5 | 7.5 | 2.00 | 4.33 | 0.33 | 0.00 | 0.00 | 17.3 | 18969 | 0.25 | 0.67 | 0.24 |

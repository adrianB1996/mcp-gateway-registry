# 2026-12-06-flows-arm-c-3

## What and why

[Finding 52](../../../../eval_docs/knowledge-graph-search/findings-log.md#52-most-tasks-need-one-server-so-one-search-finds-the-whole-flow-and-memory-has-nothing-to-shorten) found that the core corpus is mostly one-server flows of at most three tools, so one search shows the whole flow and memory has nothing to shorten. This run uses `corpus-flows.json`: every core server and skill plus a payroll server (PayLine), with only 24 long goals as tasks, each needing 4 to 6 tools on 2 to 4 servers. 18 goals repeat over three rounds with a different phrasing each round, and 6 are held out to round 3; the step limit is 60. Three arm B runs and three arm C runs alternated, all with the same search tool, which takes an optional `use_case`. This is arm C (memory on, matched on `use_case`), run 3 of 3. Memory is cleared at the start of every run.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use (flow-erasure and flow-campaign-launch), failed the registry's security scan (YARA flagged `export_segment` as credential harvesting) and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

Three runs per arm, each task's mean completion paired (bootstrap, 95%), from `compare_runs.py --also-a/--also-b --corpus tests/fixtures/brain_eval/corpus-flows.json`:

| Slice | n | Arm B | Arm C | Difference |
|---|---|---|---|---|
| All | 60 | 0.206 | 0.367 | +0.161 (+0.072 to +0.256) |
| All, clean completion | 60 | 0.194 | 0.367 | +0.172 (+0.089 to +0.261) |
| Round 1, repeated (memory still empty) | 18 | 0.278 | 0.315 | +0.037 (-0.111 to +0.185) |
| Round 2, repeated | 18 | 0.185 | 0.389 | +0.204 (+0.056 to +0.389) |
| Round 3, repeated | 18 | 0.167 | 0.426 | +0.259 (+0.074 to +0.444) |
| Round 3, held-out | 6 | 0.167 | 0.278 | +0.111 (+0.000 to +0.222) |
| Arm C's lead, round 1 to round 3 | 18 | 0.037 | 0.259 | +0.222 (+0.037 to +0.426) |

Arm C is ahead in each pair of runs (clean completion 0.22 to 0.27, 0.22 to 0.42, 0.15 to 0.42). Arm B falls from round 1 to round 3 because each round uses another phrasing, and round 3's ended in more empty answers in both arms (11 and 9 of 54), so only a round against itself counts.

Effort, pooled over the three runs of each arm:

| Round 3, repeated goals | Arm B | Arm C |
|---|---|---|
| Searches per task | 1.85 | 1.70 |
| Steps per task | 12.0 | 8.5 |
| Tool calls per task | 9.26 | 5.83 |
| Unneeded calls per task | 2.11 | 0.26 |
| Median time per task | 17.5 s | 15.1 s |
| Prompt tokens per task, all steps | 152,000 | 96,000 |
| Search latency | 0.21 s | 0.25 s |

Unrequested writes over all 180 task runs: 0.244 to 0.122 per task.

| What memory added | Round 2 | Round 3 | Round 3, held-out |
|---|---|---|---|
| Searches with additions | 65 of 69 | 81 of 92 | 11 of 40 |
| Precision of additions | 0.80 | 0.81 | 0.30 |
| Coverage of expected tools | 0.67 | 0.88 | 0.09 |
| Tasks offered every tool they needed | 17 of 54 | 31 of 54 | 0 of 18 |
| Completion when offered every tool | 0.76 | 0.61 | - |
| Completion otherwise | 0.22 | 0.17 | - |

Where the first search already offered the whole flow (47 task runs in rounds 2 and 3), arm C made 1.19 searches and 8.4 steps and completed 0.66; the same tasks in arm B made 1.60 searches and 10.7 steps and completed 0.20. Tasks that ended in an empty answer after a dropped tool call ([finding 53](../../../../eval_docs/knowledge-graph-search/findings-log.md#53-gemma412b-on-ollama-drops-tool-calls-with-long-arguments)): 20 of 180 in arm B, 16 in arm C; without them, completion is 0.231 against 0.402. The verdict is in [finding 54](../../../../eval_docs/knowledge-graph-search/findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third).

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 83 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:007cb2d226e5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:086941da7d7f` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 21.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-arm-c-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.42: completed with no call to a tool that changes something unless the task expects it. 6 unrequested writes in 5 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.42 |
| Split hidden | 36 | 0.39 |
| Split tuning | 24 | 0.46 |
| 4 expected tools | 27 | 0.74 |
| 5 expected tools | 27 | 0.19 |
| 6 expected tools | 6 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.39 | 0.39 | 13.0 | 9.3 | 1.44 | 10.28 | 3.56 | 0.06 | 0.22 | 17.4 | 15188 | 0.00 | - | 0.26 |
| round 2, repeated | 18 | 0.39 | 0.39 | 10.6 | 7.9 | 1.33 | 8.00 | 0.33 | 0.11 | 0.06 | 15.5 | 13269 | 0.92 | 0.77 | 0.25 |
| round 3, repeated | 18 | 0.50 | 0.50 | 8.7 | 7.4 | 1.67 | 6.11 | 0.28 | 0.00 | 0.06 | 14.5 | 14276 | 0.90 | 0.89 | 0.25 |
| round 3, held-out | 6 | 0.33 | 0.33 | 8.3 | 9.5 | 2.33 | 4.50 | 0.67 | 0.00 | 0.00 | 17.4 | 20003 | 0.21 | 0.67 | 0.25 |

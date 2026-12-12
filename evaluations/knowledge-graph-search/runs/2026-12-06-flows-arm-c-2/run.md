# 2026-12-06-flows-arm-c-2

## What and why

[Finding 52](../../../../eval_docs/knowledge-graph-search/findings-log.md#52-most-tasks-need-one-server-so-one-search-finds-the-whole-flow-and-memory-has-nothing-to-shorten) found that the core corpus is mostly one-server flows of at most three tools, so one search shows the whole flow and memory has nothing to shorten. This run uses `corpus-flows.json`: every core server and skill plus a payroll server (PayLine), with only 24 long goals as tasks, each needing 4 to 6 tools on 2 to 4 servers. 18 goals repeat over three rounds with a different phrasing each round, and 6 are held out to round 3; the step limit is 60. Three arm B runs and three arm C runs alternated, all with the same search tool, which takes an optional `use_case`. This is arm C (memory on, matched on `use_case`), run 2 of 3. Memory is cleared at the start of every run.

**Security override, local only.** The fake `audiencelab` server, which two flow goals use (flow-erasure and flow-campaign-launch), failed the registry's security scan (YARA flagged `export_segment` as credential harvesting) and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

The verdict is in [finding 54](../../../../eval_docs/knowledge-graph-search/findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third); the three-run tables are on [flows-arm-c-3](../2026-12-06-flows-arm-c-3/run.md).

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 81 uncommitted file changes |
| Corpus | flows, SHA-256 `e93795b8deb2...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:007cb2d226e5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:086941da7d7f` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 20.7 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-arm-c-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60 --arm C --memory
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
| 4 expected tools | 27 | 0.70 |
| 5 expected tools | 27 | 0.19 |
| 6 expected tools | 6 | 0.17 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.33 | 0.33 | 11.7 | 9.3 | 1.56 | 8.72 | 1.94 | 0.17 | 0.17 | 16.4 | 15082 | 0.00 | - | 0.25 |
| round 2, repeated | 18 | 0.44 | 0.44 | 8.8 | 8.1 | 1.17 | 6.44 | 0.28 | 0.00 | 0.06 | 14.3 | 11693 | 1.00 | 0.86 | 0.25 |
| round 3, repeated | 18 | 0.50 | 0.50 | 9.1 | 7.9 | 1.67 | 6.44 | 0.28 | 0.00 | 0.11 | 14.3 | 14381 | 0.87 | 0.96 | 0.25 |
| round 3, held-out | 6 | 0.33 | 0.33 | 7.7 | 8.0 | 2.33 | 3.83 | 0.33 | 0.00 | 0.00 | 17.9 | 20658 | 0.43 | 0.83 | 0.25 |

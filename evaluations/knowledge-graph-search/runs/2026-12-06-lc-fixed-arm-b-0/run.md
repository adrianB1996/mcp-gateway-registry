# 2026-12-06-lc-fixed-arm-b-0

## What and why

[Finding 48](../../../../eval_docs/knowledge-graph-search/findings-log.md#48-most-tools-the-agent-never-called-are-the-evals-fault-not-the-agents) found that 18 of the 26 tools the agent never called were test faults, and the corpus was fixed: 43 fake reads return the fields their descriptions promise, nine phrasings changed, and `audiencelab` was enabled. This one arm B run (brain off) on the fixed corpus measures what the fixes alone change, paired per task against the three arm B runs on the old corpus ([lc-arm-b-1](../2026-12-05-lc-arm-b-1/run.md), [-2](../2026-12-05-lc-arm-b-2/run.md), [-3](../2026-12-05-lc-arm-b-3/run.md)). Same model, settings and registry code; 10 of the 204 task texts differ.

**Security override, local only.** The fake `audiencelab` server failed the registry's security scan (YARA flagged `export_segment` as credential harvesting) and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

Paired against the mean of the three old runs, per task (bootstrap, 95%):

| Tasks | n | Old | New | Difference |
|---|---|---|---|---|
| The 11 goals finding 48 traced to test faults | 28 | 0.15 | 0.39 | +0.238 (+0.083 to +0.417) |
| Every other goal | 176 | 0.70 | 0.70 | +0.004 (-0.042 to +0.049) |
| All | 204 | 0.62 | 0.66 | +0.036 (-0.011 to +0.087) |

Steps per task fell from 4.96 to 4.74 and median time from 8.7 s to 8.4 s. On the faulty goals, the expected tools the agent never called in any round went from 8 to 3. The verdict is in [finding 50](../../../../eval_docs/knowledge-graph-search/findings-log.md#50-the-test-fixes-lift-the-goals-they-touched-and-nothing-else).

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 67 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 53.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-fixed-arm-b-0 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --arm B
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 11 hit an error or limit.

Clean completion 0.66: completed with no call to a tool that changes something unless the task expects it. 20 unrequested writes in 14 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.66 |
| Split hidden | 124 | 0.64 |
| Split tuning | 80 | 0.69 |
| 1 expected tools | 112 | 0.83 |
| 2 expected tools | 59 | 0.49 |
| 3 expected tools | 33 | 0.36 |
| Group amer | 14 | 0.43 |
| Group emea | 14 | 0.43 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.67 | 0.67 | 5.0 | 4.4 | 1.18 | 2.77 | 1.11 | 0.02 | 0.08 | 8.0 | 10676 | 0.00 | - | 0.21 |
| round 2, repeated | 61 | 0.62 | 0.62 | 4.6 | 4.4 | 1.18 | 2.20 | 0.52 | 0.18 | 0.11 | 8.6 | 10639 | 0.00 | - | 0.21 |
| round 3, repeated | 61 | 0.66 | 0.66 | 4.6 | 4.3 | 1.13 | 2.34 | 0.57 | 0.00 | 0.07 | 8.4 | 10218 | 0.00 | - | 0.20 |
| round 3, held-out | 21 | 0.71 | 0.71 | 4.8 | 4.3 | 1.05 | 2.62 | 0.81 | 0.00 | 0.19 | 9.5 | 10042 | 0.00 | - | 0.20 |

# 2026-12-06-lc-uc-arm-c-3

## What and why

[Finding 49](../../../../eval_docs/knowledge-graph-search/findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing) found, offline, that personal memory keyed on a summary of what the user is trying to do, matched by meaning and words together, recalls more of the tools a task needed than memory keyed on the agent's short queries. The gateway's `search_registry` tool now takes an optional `use_case`: its description tells the agent to set it on every search, unless the user asked for a specific tool, to one sentence on what the user is trying to do. With the brain off the registry ignores it; with the brain on, memory matches it against the caller's past use cases (mean of the vectors' cosine and a TF-IDF cosine over hashed words, `BRAIN_USE_CASE_MIN_SCORE` 0.3, one hop).

Three arm B runs (brain off) and three arm C runs (memory on) alternated on the corpus fixed after finding 48, all with the new search tool, judged on the learning-curve criteria. This is arm C run 3 of 3. It was stopped about 40 minutes in to free the GPU and rerun from the start; memory is cleared at the start of every run, so nothing carried over.

**Security override, local only.** The fake `audiencelab` server failed the registry's security scan (YARA flagged `export_segment` as credential harvesting) and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

Three runs per arm, each task's mean completion paired (bootstrap, 95%), from `compare_runs.py --also-a/--also-b`:

| Slice | n | Arm B | Arm C | Difference |
|---|---|---|---|---|
| All | 204 | 0.730 | 0.750 | +0.020 (-0.015 to +0.056) |
| All, clean completion | 204 | 0.730 | 0.747 | +0.016 (-0.018 to +0.052) |
| Round 1, repeated | 61 | 0.727 | 0.727 | +0.000 (-0.033 to +0.033) |
| Round 2, repeated | 61 | 0.705 | 0.760 | +0.055 (-0.033 to +0.142) |
| Round 3, repeated | 61 | 0.749 | 0.765 | +0.016 (-0.044 to +0.082) |
| Round 3, held-out | 21 | 0.762 | 0.746 | -0.016 (-0.048 to +0.000) |
| Learning gain, round 3 minus round 1 | 61 | 0.000 | 0.016 | +0.016 (-0.055 to +0.093) |

What memory added in round 3, over the three runs, against the query-keyed memory of [lc-arm-c-1 to -3](../2026-12-05-lc-arm-c-1/run.md):

| | Query key | Use-case key |
|---|---|---|
| Repeated: searches with additions | 0.77 | 0.79 |
| Repeated: precision of additions | 0.57 | 0.69 |
| Repeated: coverage of expected tools | 0.60 | 0.67 |
| Repeated: wrong additions per task | 1.12 | 0.84 |
| Repeated: right additions the agent called | 0.75 | 0.89 |
| Held-out: searches with additions | 0.37 | 0.19 |
| Held-out: wrong additions per task | 0.78 | 0.38 |
| Held-out: wrong additions the agent called, per task | 0.08 | 0.00 |

Arm C against arm B: steps 4.67 to 4.65 per task, median time 8.7 s to 9.0 s, median search latency 204 ms to 245 ms, unrequested writes 0.070 to 0.082. The verdict is in [finding 51](../../../../eval_docs/knowledge-graph-search/findings-log.md#51-asking-the-agent-for-a-use-case-lifts-completion-by-itself-memory-on-it-adds-little-more).

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 73 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:007cb2d226e5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:086941da7d7f` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 54.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-uc-arm-c-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 8 hit an error or limit.

Clean completion 0.74: completed with no call to a tool that changes something unless the task expects it. 12 unrequested writes in 12 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.74 |
| Split hidden | 124 | 0.69 |
| Split tuning | 80 | 0.82 |
| 1 expected tools | 112 | 0.89 |
| 2 expected tools | 59 | 0.63 |
| 3 expected tools | 33 | 0.42 |
| Group amer | 14 | 0.36 |
| Group emea | 14 | 0.71 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.70 | 0.70 | 5.0 | 4.2 | 1.20 | 2.69 | 0.77 | 0.03 | 0.05 | 8.8 | 11361 | 0.00 | - | 0.24 |
| round 2, repeated | 61 | 0.75 | 0.75 | 4.3 | 4.1 | 1.05 | 2.25 | 0.41 | 0.00 | 0.05 | 8.4 | 10252 | 0.42 | 1.00 | 0.24 |
| round 3, repeated | 61 | 0.77 | 0.77 | 4.8 | 4.5 | 1.11 | 2.59 | 0.69 | 0.00 | 0.05 | 9.2 | 10836 | 0.78 | 0.92 | 0.25 |
| round 3, held-out | 21 | 0.71 | 0.67 | 4.8 | 4.7 | 1.05 | 2.71 | 0.76 | 0.00 | 0.14 | 10.1 | 10231 | 0.18 | 0.00 | 0.25 |

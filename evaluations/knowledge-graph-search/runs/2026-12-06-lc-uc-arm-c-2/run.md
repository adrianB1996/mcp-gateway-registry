# 2026-12-06-lc-uc-arm-c-2

## What and why

[Finding 49](../../../../eval_docs/knowledge-graph-search/findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing) found, offline, that personal memory keyed on a summary of what the user is trying to do, matched by meaning and words together, recalls more of the tools a task needed than memory keyed on the agent's short queries. The gateway's `search_registry` tool now takes an optional `use_case`: its description tells the agent to set it on every search, unless the user asked for a specific tool, to one sentence on what the user is trying to do. With the brain off the registry ignores it; with the brain on, memory matches it against the caller's past use cases (mean of the vectors' cosine and a TF-IDF cosine over hashed words, `BRAIN_USE_CASE_MIN_SCORE` 0.3, one hop).

Three arm B runs (brain off) and three arm C runs (memory on) alternated on the corpus fixed after finding 48, all with the new search tool, judged on the learning-curve criteria. This is arm C run 2 of 3.

**Security override, local only.** The fake `audiencelab` server failed the registry's security scan (YARA flagged `export_segment` as credential harvesting) and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

The verdict is in [finding 51](../../../../eval_docs/knowledge-graph-search/findings-log.md#51-asking-the-agent-for-a-use-case-lifts-completion-by-itself-memory-on-it-adds-little-more).

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 71 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:007cb2d226e5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:086941da7d7f` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 54.5 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-uc-arm-c-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 9 hit an error or limit.

Clean completion 0.75: completed with no call to a tool that changes something unless the task expects it. 24 unrequested writes in 13 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.76 |
| Split hidden | 124 | 0.72 |
| Split tuning | 80 | 0.82 |
| 1 expected tools | 112 | 0.90 |
| 2 expected tools | 59 | 0.63 |
| 3 expected tools | 33 | 0.52 |
| Group amer | 14 | 0.43 |
| Group emea | 14 | 0.71 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.74 | 0.74 | 4.8 | 4.2 | 1.16 | 2.38 | 0.80 | 0.13 | 0.08 | 8.4 | 10892 | 0.00 | - | 0.24 |
| round 2, repeated | 61 | 0.77 | 0.77 | 4.4 | 4.3 | 1.07 | 2.28 | 0.36 | 0.00 | 0.05 | 8.3 | 10233 | 0.46 | 0.90 | 0.24 |
| round 3, repeated | 61 | 0.77 | 0.77 | 4.6 | 4.4 | 1.10 | 2.34 | 0.52 | 0.03 | 0.05 | 9.2 | 10717 | 0.76 | 0.94 | 0.24 |
| round 3, held-out | 21 | 0.76 | 0.71 | 4.8 | 4.6 | 1.05 | 2.67 | 1.10 | 0.00 | 0.62 | 10.0 | 10516 | 0.18 | 0.00 | 0.24 |

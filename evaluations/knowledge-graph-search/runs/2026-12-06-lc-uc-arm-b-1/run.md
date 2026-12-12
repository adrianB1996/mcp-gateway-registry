# 2026-12-06-lc-uc-arm-b-1

## What and why

[Finding 49](../../../../eval_docs/knowledge-graph-search/findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing) found, offline, that personal memory keyed on a summary of what the user is trying to do, matched by meaning and words together, recalls more of the tools a task needed than memory keyed on the agent's short queries. The gateway's `search_registry` tool now takes an optional `use_case`: its description tells the agent to set it on every search, unless the user asked for a specific tool, to one sentence on what the user is trying to do. With the brain off the registry ignores it; with the brain on, memory matches it against the caller's past use cases (mean of the vectors' cosine and a TF-IDF cosine over hashed words, `BRAIN_USE_CASE_MIN_SCORE` 0.3, one hop).

Three arm B runs (brain off) and three arm C runs (memory on) alternated on the corpus fixed after finding 48, all with the new search tool, judged on the learning-curve criteria. This is arm B run 1 of 3.

**Security override, local only.** The fake `audiencelab` server failed the registry's security scan (YARA flagged `export_segment` as credential harvesting) and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

The verdict is in [finding 51](../../../../eval_docs/knowledge-graph-search/findings-log.md#51-asking-the-agent-for-a-use-case-lifts-completion-by-itself-memory-on-it-adds-little-more).

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 68 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:007cb2d226e5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:086941da7d7f` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 53.4 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-uc-arm-b-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --arm B
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 3 hit an error or limit.

Clean completion 0.72: completed with no call to a tool that changes something unless the task expects it. 19 unrequested writes in 15 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.72 |
| Split hidden | 124 | 0.69 |
| Split tuning | 80 | 0.76 |
| 1 expected tools | 112 | 0.88 |
| 2 expected tools | 59 | 0.64 |
| 3 expected tools | 33 | 0.33 |
| Group amer | 14 | 0.36 |
| Group emea | 14 | 0.71 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.72 | 0.72 | 4.9 | 4.3 | 1.13 | 2.52 | 0.89 | 0.03 | 0.11 | 8.4 | 10587 | 0.00 | - | 0.21 |
| round 2, repeated | 61 | 0.69 | 0.69 | 4.5 | 4.4 | 1.13 | 2.30 | 0.44 | 0.00 | 0.07 | 8.2 | 10628 | 0.00 | - | 0.20 |
| round 3, repeated | 61 | 0.74 | 0.74 | 4.5 | 4.4 | 1.11 | 2.21 | 0.54 | 0.05 | 0.05 | 9.3 | 10726 | 0.00 | - | 0.20 |
| round 3, held-out | 21 | 0.76 | 0.76 | 4.5 | 4.6 | 1.10 | 2.38 | 0.76 | 0.00 | 0.24 | 9.9 | 10612 | 0.00 | - | 0.20 |

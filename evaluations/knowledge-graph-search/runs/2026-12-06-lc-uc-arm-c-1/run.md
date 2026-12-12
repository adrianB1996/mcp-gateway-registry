# 2026-12-06-lc-uc-arm-c-1

## What and why

[Finding 49](../../../../eval_docs/knowledge-graph-search/findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing) found, offline, that personal memory keyed on a summary of what the user is trying to do, matched by meaning and words together, recalls more of the tools a task needed than memory keyed on the agent's short queries. The gateway's `search_registry` tool now takes an optional `use_case`: its description tells the agent to set it on every search, unless the user asked for a specific tool, to one sentence on what the user is trying to do. With the brain off the registry ignores it; with the brain on, memory matches it against the caller's past use cases (mean of the vectors' cosine and a TF-IDF cosine over hashed words, `BRAIN_USE_CASE_MIN_SCORE` 0.3, one hop).

Three arm B runs (brain off) and three arm C runs (memory on) alternated on the corpus fixed after finding 48, all with the new search tool, judged on the learning-curve criteria. This is arm C run 1 of 3.

**Security override, local only.** The fake `audiencelab` server failed the registry's security scan (YARA flagged `export_segment` as credential harvesting) and was enabled with the admin toggle at the user's decision; see [the eval README](../../../../scripts/brain_eval/README.md#a-fake-server-enabled-after-a-failed-security-scan). Do not do this on a real deployment.

The verdict is in [finding 51](../../../../eval_docs/knowledge-graph-search/findings-log.md#51-asking-the-agent-for-a-use-case-lifts-completion-by-itself-memory-on-it-adds-little-more).

## Setup

| | |
|---|---|
| Date | 2026-12-06 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 69 uncommitted file changes |
| Corpus | core, SHA-256 `304bdacc3d9d...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:007cb2d226e5` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:086941da7d7f` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 55.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name lc-uc-arm-c-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-06 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 204 task runs, 8 hit an error or limit.

Clean completion 0.75: completed with no call to a tool that changes something unless the task expects it. 14 unrequested writes in 13 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 204 | 0.75 |
| Split hidden | 124 | 0.69 |
| Split tuning | 80 | 0.84 |
| 1 expected tools | 112 | 0.90 |
| 2 expected tools | 59 | 0.64 |
| 3 expected tools | 33 | 0.42 |
| Group amer | 14 | 0.36 |
| Group emea | 14 | 0.71 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 61 | 0.74 | 0.74 | 5.0 | 4.2 | 1.16 | 2.67 | 0.85 | 0.05 | 0.07 | 8.6 | 11137 | 0.00 | - | 0.25 |
| round 2, repeated | 61 | 0.75 | 0.75 | 4.3 | 4.1 | 1.03 | 2.20 | 0.41 | 0.00 | 0.08 | 8.4 | 10317 | 0.43 | 0.96 | 0.24 |
| round 3, repeated | 61 | 0.75 | 0.75 | 4.7 | 4.4 | 1.08 | 2.44 | 0.61 | 0.03 | 0.05 | 9.3 | 10638 | 0.76 | 0.96 | 0.25 |
| round 3, held-out | 21 | 0.76 | 0.76 | 4.2 | 4.4 | 1.10 | 2.10 | 0.62 | 0.00 | 0.10 | 9.6 | 10595 | 0.17 | 0.00 | 0.25 |

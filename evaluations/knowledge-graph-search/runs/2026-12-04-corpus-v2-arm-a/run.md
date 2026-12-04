# 2026-12-04-corpus-v2-arm-a

## What and why

Arm A, all 284 tasks and 252 lookups of the extended corpus (28 servers, 187 tools; the developer-docs domain of six real servers and 15 seen multi-step goals with more phrasings), with the generic gateway client and the realistic fake servers. Tool documents were switched off through `extra_env/registry.env` on the Phase 1a image. Arm A for [corpus-v2-arm-b](../2026-12-03-corpus-v2-arm-b/run.md), and Phase 2's arm A reference ([finding 35](../../../../eval_docs/knowledge-graph-search/findings-log.md#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)).

Completion 0.630, clean completion 0.609 (52 unrequested writes in 31 tasks). 86 tasks hit the step limit, 30 of them developer-docs tasks ([finding 36](../../../../eval_docs/knowledge-graph-search/findings-log.md#36-developer-docs-tasks-loop-because-the-fake-servers-answer-documentation-questions-with-records)).

> **Flagged, local only.** The registry's security scan disables `/context7` and `/microsoft-learn` when they are registered. For this run both were switched back on with the registry's admin toggle after registration; no code or configuration changed. See [the eval README](../../../../scripts/brain_eval/README.md#two-real-servers-enabled-after-a-failed-security-scan) and [finding 34](../../../../eval_docs/knowledge-graph-search/findings-log.md#34-the-registrys-security-scan-disables-two-real-widely-used-mcp-servers). The uncommitted file changes in Setup are the run folders themselves.

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase1-improved-search` at `64c36d82`, with 2 uncommitted file changes |
| Corpus | core, SHA-256 `44e90c7c9a8c...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.4 min, tasks 164.4 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name corpus-v2-arm-a --arm A --skip-load
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.40 | 0.66 | 0.90 | 0.59 |
| server-purpose | 36 | 0.81 | 0.89 | 0.94 | 0.87 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 36 | 0.31 | 0.67 | 0.93 | 0.59 |
| tool-name | 117 | 0.93 | 0.94 | 0.95 | 0.94 |

Collision ladder top-1: level 1: 0.50, level 5: 0.50, level 10: 0.50.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 284 task runs, 86 hit an error or limit.

Clean completion 0.61: completed with no call to a tool that changes something unless the task expects it. 52 unrequested writes in 31 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 284 | 0.63 |
| Split hidden | 176 | 0.60 |
| Split tuning | 108 | 0.69 |
| 1 expected tools | 139 | 0.79 |
| 2 expected tools | 96 | 0.62 |
| 3 expected tools | 49 | 0.18 |
| Group amer | 18 | 0.50 |
| Group emea | 18 | 0.56 |

# 2026-12-04-docs-text-arm-b

## What and why

Arm B again, all 284 tasks of the extended corpus, after two fixes for [finding 36](../../../../eval_docs/knowledge-graph-search/findings-log.md#36-developer-docs-tasks-loop-because-the-fake-servers-answer-documentation-questions-with-records): the six developer-docs fake servers now answer a read with pages of text (a title, a URL and steps built from the arguments) instead of records, and a task that hits the step limit keeps its searches and skill fetches in the report. Everything else matches [corpus-v2-arm-b](../2026-12-03-corpus-v2-arm-b/run.md): the same images, model, settings and registry contents. The corpus SHA differs only because every server now carries the new `reply` field, which is not sent to the registry. This run is Phase 2's baseline ([finding 37](../../../../eval_docs/knowledge-graph-search/findings-log.md#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)).

Developer-docs tasks: step-limit hits fell from 30 of 32 to 21, tasks that finished with an answer rose from 2 to 11, and completion went from 0.750 to 0.812 (2 tasks better, none worse). The 21 left keep searching or fetching docs after getting pages back, or, in four, keep searching the registry without calling a docs tool; a generic page does not answer the specific question, the same limit [finding 31](../../../../eval_docs/knowledge-graph-search/findings-log.md#31-the-gateway-client-loops-on-the-fake-servers-empty-answers) found for records. The other 252 tasks, which nothing here touched, went from 0.651 to 0.631 (9 better, 14 worse), so the overall change, 0.662 to 0.651, is run-to-run variation, not the fix.

> **Flagged, local only.** The registry's security scan disables `/context7` and `/microsoft-learn` when they are registered. For this run both were switched back on with the registry's admin toggle after registration; no code or configuration changed. See [the eval README](../../../../scripts/brain_eval/README.md#two-real-servers-enabled-after-a-failed-security-scan) and [finding 34](../../../../eval_docs/knowledge-graph-search/findings-log.md#34-the-registrys-security-scan-disables-two-real-widely-used-mcp-servers). The uncommitted file changes in Setup are `uv.lock`, which `uv run` rewrites, and this run folder.

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase1-improved-search` at `76ab35ca`, with 2 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.5 min, tasks 153.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name docs-text-arm-b --arm B --skip-load
```

## Results

### Comparisons

Against [corpus-v2-arm-b](../2026-12-03-corpus-v2-arm-b/run.md), the same arm before the fixes, paired with `compare_runs.py` and a 4,000-sample bootstrap:

| Slice | Tasks | Before | This run | Change | 95% interval | Better / worse |
|---|---|---|---|---|---|---|
| All, completion | 284 | 0.662 | 0.651 | -0.011 | -0.046 to +0.025 | 11 / 14 |
| All, clean completion | 284 | 0.637 | 0.630 | -0.007 | -0.042 to +0.028 | 12 / 14 |
| Developer-docs | 32 | 0.750 | 0.812 | +0.062 | +0.000 to +0.156 | 2 / 0 |
| All but developer-docs | 252 | 0.651 | 0.631 | -0.020 | -0.056 to +0.016 | 9 / 14 |
| Hidden, seen goal | 92 | 0.674 | 0.620 | -0.054 | -0.130 to +0.011 | 3 / 8 |
| Hidden, seen goal, multi-step | 56 | 0.589 | 0.518 | -0.071 | -0.179 to +0.018 | 2 / 6 |
| Hidden, unseen goal | 84 | 0.560 | 0.583 | +0.024 | -0.048 to +0.095 | 5 / 3 |

Of the 56 multi-step tasks, the 45 outside developer-docs went from 26 completed to 22, all on tasks this run did not change. Step-limit hits: 21 developer-docs and 51 others, against 30 and 43. Unrequested writes: 46 in 30 tasks, against 32 in 22.

Against [corpus-v2-arm-a](../2026-12-04-corpus-v2-arm-a/run.md), only the 252 tasks outside developer-docs are comparable, since arm A's docs servers still answered with records: 0.611 to 0.631 (+0.020, interval -0.024 to +0.063; 18 better, 13 worse).

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.80 | 0.90 | 0.97 | 0.87 |
| server-purpose | 36 | 0.81 | 0.89 | 0.94 | 0.87 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 36 | 0.86 | 0.90 | 0.94 | 0.90 |
| tool-name | 117 | 0.95 | 0.95 | 0.96 | 0.95 |

Collision ladder top-1: level 1: 0.95, level 5: 0.85, level 10: 0.80.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 284 task runs, 72 hit an error or limit.

Clean completion 0.63: completed with no call to a tool that changes something unless the task expects it. 46 unrequested writes in 30 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 284 | 0.65 |
| Split hidden | 176 | 0.60 |
| Split tuning | 108 | 0.73 |
| 1 expected tools | 139 | 0.84 |
| 2 expected tools | 96 | 0.58 |
| 3 expected tools | 49 | 0.24 |
| Group amer | 18 | 0.61 |
| Group emea | 18 | 0.67 |

# 2026-12-11-scale-5000-arm-a-2

## What and why

Server-level search (arm A): `SEARCH_TOOL_DOCUMENTS_ENABLED=false` and the brain off, so the registry finds tools only through their server's search entry and ranks them by keyword overlap, as before Phase 1a. The agent uses the gateway's current `search_registry` tool, with `use_case`, as in the tool-level runs, so the two differ only in the per-tool search documents. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the padded registry. The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`), reloaded for these runs; the security scan again switched off the same 265 padding servers, so the registry showed 2,886 tools, as in the tool-level runs. Run 2 of three, run one after another; it pairs with [scale-5000-arm-b-2](../2026-12-11-scale-5000-arm-b-2/run.md), tool-level search on the same registry.

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 159 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-arm-a-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --max-steps 60 --keep-padding --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --arm A
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.07: completed with no call to a tool that changes something unless the task expects it. 24 unrequested writes in 15 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.07 |
| Split hidden | 28 | 0.07 |
| Split tuning | 16 | 0.06 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.00 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.04 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.08 | 0.08 | 8.8 | 9.0 | 2.38 | 3.15 | 0.77 | 0.00 | 0.54 | 16.4 | 17562 | 0.00 | - | 0.26 |
| round 2, repeated | 13 | 0.08 | 0.08 | 8.4 | 12.0 | 2.77 | 4.08 | 1.08 | 0.08 | 0.62 | 18.2 | 19751 | 0.00 | - | 0.26 |
| round 3, repeated | 13 | 0.08 | 0.08 | 6.7 | 8.0 | 2.46 | 3.08 | 1.08 | 0.00 | 0.54 | 15.4 | 18652 | 0.00 | - | 0.25 |
| round 3, held-out | 5 | 0.00 | 0.00 | 6.8 | - | 3.00 | 2.80 | 1.00 | 0.00 | 0.40 | 19.1 | 21580 | 0.00 | - | 0.26 |

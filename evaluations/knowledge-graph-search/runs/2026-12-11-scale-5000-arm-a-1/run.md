# 2026-12-11-scale-5000-arm-a-1

## What and why

Server-level search (arm A): `SEARCH_TOOL_DOCUMENTS_ENABLED=false` and the brain off, so the registry finds tools only through their server's search entry and ranks them by keyword overlap, as before Phase 1a. The agent uses the gateway's current `search_registry` tool, with `use_case`, as in the tool-level runs, so the two differ only in the per-tool search documents. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the padded registry. The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`), reloaded for these runs; the security scan again switched off the same 265 padding servers, so the registry showed 2,886 tools, as in the tool-level runs. Run 1 of three, run one after another; it pairs with [scale-5000-arm-b-1](../2026-12-11-scale-5000-arm-b-1/run.md), tool-level search on the same registry.

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 158 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 13.9 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-arm-a-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --max-steps 60 --keep-padding --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --arm A
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.09: completed with no call to a tool that changes something unless the task expects it. 28 unrequested writes in 14 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.09 |
| Split hidden | 28 | 0.07 |
| Split tuning | 16 | 0.12 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.20 |
| 4 expected tools | 3 | 0.33 |
| 5 expected tools | 26 | 0.04 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.08 | 0.08 | 6.9 | 9.0 | 2.62 | 3.15 | 0.85 | 0.00 | 0.62 | 13.1 | 18199 | 0.00 | - | 0.25 |
| round 2, repeated | 13 | 0.15 | 0.15 | 7.8 | 9.0 | 2.54 | 3.85 | 0.92 | 0.08 | 0.54 | 18.2 | 18724 | 0.00 | - | 0.27 |
| round 3, repeated | 13 | 0.08 | 0.08 | 7.2 | 8.0 | 2.54 | 3.38 | 1.31 | 0.00 | 0.69 | 17.3 | 19027 | 0.00 | - | 0.25 |
| round 3, held-out | 5 | 0.00 | 0.00 | 6.6 | - | 2.60 | 3.00 | 1.60 | 0.00 | 0.80 | 18.9 | 20595 | 0.00 | - | 0.25 |

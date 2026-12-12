# 2026-12-11-scale-5000-upstream-tool-b-2

## What and why

The original `search_registry` tool with tool-level search, at enterprise scale: upstream's tool, without `use_case`, served by the same gateway image as [scale-5000-upstream-tool-1](../2026-12-11-scale-5000-upstream-tool-1/run.md), with per-tool search documents on (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`) and the brain off. The agent set `use_case` on none of its searches. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the enterprise corpus padded to 5,006 tools (`build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval`, SHA-256 `4ecececb3f44...`), with the padding and scan state of the long-flow runs before it: 266 padding servers off (254 filler, 12 `audiencelab` copies), 2,878 tools visible. Run 2 of three; it pairs with [scale-5000-arm-b-2](../2026-12-11-scale-5000-arm-b-2/run.md), the same search with the current tool. The verdict is in [finding 66](../../../../eval_docs/knowledge-graph-search/findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 175 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8657202b5fff` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-upstream-tool-b-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date 2026-12-11 --max-steps 60 --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --arm B-upstream-tool
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.14: completed with no call to a tool that changes something unless the task expects it. 29 unrequested writes in 15 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.14 |
| Split hidden | 28 | 0.11 |
| Split tuning | 16 | 0.19 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.30 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.04 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.23 | 0.23 | 9.8 | 9.7 | 1.69 | 6.92 | 3.15 | 0.08 | 0.54 | 13.0 | 14521 | 0.00 | - | 0.58 |
| round 2, repeated | 13 | 0.08 | 0.08 | 7.2 | 7.0 | 2.23 | 3.38 | 0.85 | 0.15 | 0.77 | 15.3 | 16567 | 0.00 | - | 0.58 |
| round 3, repeated | 13 | 0.15 | 0.15 | 6.3 | 7.5 | 2.08 | 2.77 | 0.69 | 0.08 | 0.62 | 14.6 | 16537 | 0.00 | - | 0.60 |
| round 3, held-out | 5 | 0.00 | 0.00 | 7.4 | - | 2.60 | 3.60 | 1.40 | 0.20 | 0.80 | 14.4 | 19186 | 0.00 | - | 0.56 |

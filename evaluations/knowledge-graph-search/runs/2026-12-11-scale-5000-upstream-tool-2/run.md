# 2026-12-11-scale-5000-upstream-tool-2

## What and why

The registry as upstream ships it, at enterprise scale: server-level search (`SEARCH_TOOL_DOCUMENTS_ENABLED=false`, brain off) and upstream's `search_registry` tool, without `use_case`. The gateway ran an image built from the current one with upstream's `servers/mcpgw/server.py` (the version before this branch's first change to it), so the tool's description and schema are upstream's and nothing else differs; the agent set `use_case` on none of its searches. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`), reloaded for these runs. The security scan switched off 266 padding servers this time (254 filler, 12 `audiencelab` copies), one filler server more than in the other scale runs, so the registry showed 2,878 tools with the same look-alike tools. Run 2 of three; it pairs with [scale-5000-arm-a-2](../2026-12-11-scale-5000-arm-a-2/run.md), the same search with the current tool.

The verdict is in [finding 66](../../../../eval_docs/knowledge-graph-search/findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 165 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8657202b5fff` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-upstream-tool-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --max-steps 60 --keep-padding --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --arm A-upstream-tool
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.09: completed with no call to a tool that changes something unless the task expects it. 39 unrequested writes in 14 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.09 |
| Split hidden | 28 | 0.07 |
| Split tuning | 16 | 0.12 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.30 |
| 4 expected tools | 3 | 0.33 |
| 5 expected tools | 26 | 0.00 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.08 | 0.08 | 9.4 | 9.0 | 2.46 | 3.54 | 1.08 | 0.08 | 0.38 | 16.2 | 17441 | 0.00 | - | 0.26 |
| round 2, repeated | 13 | 0.08 | 0.08 | 8.9 | 6.0 | 2.38 | 5.08 | 2.15 | 0.00 | 1.85 | 14.7 | 17245 | 0.00 | - | 0.26 |
| round 3, repeated | 13 | 0.15 | 0.15 | 6.5 | 7.0 | 2.15 | 3.15 | 1.08 | 0.00 | 0.69 | 13.7 | 16441 | 0.00 | - | 0.25 |
| round 3, held-out | 5 | 0.00 | 0.00 | 11.0 | - | 2.20 | 2.60 | 0.80 | 5.40 | 0.20 | 16.7 | 16194 | 0.00 | - | 0.32 |

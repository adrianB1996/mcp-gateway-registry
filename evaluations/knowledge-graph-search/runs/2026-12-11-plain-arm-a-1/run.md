# 2026-12-11-plain-arm-a-1

## What and why

Server-level search (arm A): `SEARCH_TOOL_DOCUMENTS_ENABLED=false` and the brain off, so the registry finds tools only through their server's search entry and ranks them by keyword overlap, as before Phase 1a. The agent uses the gateway's current `search_registry` tool, with `use_case`, as in the tool-level runs, so the two differ only in the per-tool search documents. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the enterprise corpus without padding, after the padding was removed. Run 1 of three; it pairs with [skill-links-arm-b-1](../2026-12-11-skill-links-arm-b-1/run.md), tool-level search on the same corpus, and with [scale-5000-arm-a-1](../2026-12-11-scale-5000-arm-a-1/run.md) at 5,000 tools.

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 161 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name plain-arm-a-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --max-steps 60 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --arm A
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.20: completed with no call to a tool that changes something unless the task expects it. 23 unrequested writes in 12 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.20 |
| Split hidden | 28 | 0.14 |
| Split tuning | 16 | 0.31 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.50 |
| 4 expected tools | 3 | 1.00 |
| 5 expected tools | 26 | 0.04 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.23 | 0.23 | 8.8 | 8.7 | 1.85 | 5.08 | 2.08 | 0.31 | 0.54 | 16.3 | 16007 | 0.00 | - | 0.19 |
| round 2, repeated | 13 | 0.15 | 0.15 | 8.6 | 6.0 | 1.77 | 3.85 | 0.69 | 1.85 | 0.69 | 14.6 | 15649 | 0.00 | - | 0.19 |
| round 3, repeated | 13 | 0.23 | 0.23 | 6.2 | 6.7 | 1.92 | 3.08 | 0.85 | 0.00 | 0.38 | 14.5 | 16340 | 0.00 | - | 0.19 |
| round 3, held-out | 5 | 0.20 | 0.20 | 11.6 | 5.0 | 1.80 | 5.80 | 0.60 | 2.60 | 0.40 | 11.6 | 14881 | 0.00 | - | 0.18 |

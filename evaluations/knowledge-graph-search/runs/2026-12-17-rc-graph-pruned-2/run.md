# 2026-12-17-rc-graph-pruned-2

## What and why

Written by run_baseline.py. Replace this line with what the run tests and why.

## Setup

| | |
|---|---|
| Date | 2026-12-17 |
| Code | `feat/kg-ontology-search` at `18a75788`, with 5 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `appworld-eval-apis:0.1.3.post1, id sha256:3c0e108eceef` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 16.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name rc-graph-pruned-2 --arm rc-graph-pruned --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --max-steps 60 --keep-padding --corpus .scratchpad/graph/lookalike/corpus-enterprise-lookalike-5000.json --client-credentials ../brain-eval/.oauth-tokens/admin-bot.json --date 2026-12-17 --caller-credentials ../brain-eval/.oauth-tokens/eval-caller-17.json --caller-credentials ../brain-eval/.oauth-tokens/eval-caller-18.json --caller-credentials ../brain-eval/.oauth-tokens/eval-caller-19.json
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.02: completed with no call to a tool that changes something unless the task expects it. 47 unrequested writes in 22 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.02 |
| Split hidden | 28 | 0.00 |
| Split tuning | 16 | 0.06 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.00 |
| 4 expected tools | 3 | 0.33 |
| 5 expected tools | 26 | 0.00 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.08 | 0.08 | 7.3 | 8.0 | 2.31 | 3.46 | 1.38 | 0.08 | 1.15 | 18.1 | 20375 | 0.00 | - | 0.21 |
| round 2, repeated | 13 | 0.00 | 0.00 | 8.8 | - | 2.62 | 4.23 | 1.85 | 0.62 | 0.69 | 19.0 | 22479 | 0.00 | - | 0.19 |
| round 3, repeated | 13 | 0.00 | 0.00 | 6.8 | - | 1.77 | 3.38 | 2.00 | 0.15 | 1.46 | 16.1 | 17638 | 0.00 | - | 0.20 |
| round 3, held-out | 5 | 0.00 | 0.00 | 6.6 | - | 2.80 | 2.20 | 0.80 | 0.60 | 0.80 | 20.0 | 23033 | 0.00 | - | 0.20 |

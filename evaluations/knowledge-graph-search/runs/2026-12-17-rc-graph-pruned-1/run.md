# 2026-12-17-rc-graph-pruned-1

## What and why

Written by run_baseline.py. Replace this line with what the run tests and why.

## Setup

| | |
|---|---|
| Date | 2026-12-17 |
| Code | `feat/kg-ontology-search` at `18a75788`, with 2 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `appworld-eval-apis:0.1.3.post1, id sha256:3c0e108eceef` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 16.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name rc-graph-pruned-1 --arm rc-graph-pruned --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --max-steps 60 --keep-padding --corpus .scratchpad/graph/lookalike/corpus-enterprise-lookalike-5000.json --client-credentials ../brain-eval/.oauth-tokens/admin-bot.json --date 2026-12-17 --caller-credentials ../brain-eval/.oauth-tokens/eval-caller-17.json --caller-credentials ../brain-eval/.oauth-tokens/eval-caller-18.json --caller-credentials ../brain-eval/.oauth-tokens/eval-caller-19.json
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.07: completed with no call to a tool that changes something unless the task expects it. 38 unrequested writes in 19 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.07 |
| Split hidden | 28 | 0.04 |
| Split tuning | 16 | 0.12 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.10 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.00 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.08 | 0.08 | 7.4 | 8.0 | 2.38 | 3.54 | 1.15 | 0.15 | 1.08 | 21.9 | 20999 | 0.00 | - | 1.39 |
| round 2, repeated | 13 | 0.08 | 0.08 | 7.6 | 9.0 | 2.77 | 3.08 | 0.85 | 0.38 | 0.62 | 23.0 | 23171 | 0.00 | - | 1.43 |
| round 3, repeated | 13 | 0.08 | 0.08 | 6.8 | 8.0 | 2.00 | 3.23 | 1.69 | 0.15 | 1.15 | 17.8 | 18720 | 0.00 | - | 1.42 |
| round 3, held-out | 5 | 0.00 | 0.00 | 5.6 | - | 2.60 | 2.20 | 0.40 | 0.00 | 0.20 | 17.7 | 22630 | 0.00 | - | 1.48 |

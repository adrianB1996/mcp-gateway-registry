# 2026-12-11-skill-links-arm-c-2

## What and why

Live test of skill step tools, arm C: personal memory on, skill step tools off; the baseline for C+links. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns) on the enterprise corpus, step limit 60, gateway client. The four arms were run in turn, one run each per pass, three passes. This is run 2. An earlier batch with the same names was void because six enterprise servers were disabled ([finding 63](../../../../eval_docs/knowledge-graph-search/findings-log.md#63-a-registry-that-has-switched-servers-off-scores-like-an-agent-that-fails-runs-now-check-first)); this batch ran after the fix, with every corpus server checked as enabled.

The verdict is in [finding 64](../../../../eval_docs/knowledge-graph-search/findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 139 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name skill-links-arm-c-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.20: completed with no call to a tool that changes something unless the task expects it. 18 unrequested writes in 10 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.20 |
| Split hidden | 28 | 0.14 |
| Split tuning | 16 | 0.31 |
| 2 expected tools | 1 | 1.00 |
| 3 expected tools | 10 | 0.50 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.00 |
| 6 expected tools | 4 | 0.25 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.23 | 0.23 | 8.7 | 7.7 | 1.54 | 5.46 | 2.62 | 0.00 | 0.38 | 14.7 | 13835 | 0.00 | - | 0.29 |
| round 2, repeated | 13 | 0.15 | 0.15 | 10.4 | 5.5 | 1.31 | 3.85 | 0.69 | 3.92 | 0.46 | 15.6 | 12010 | 0.94 | 0.88 | 0.27 |
| round 3, repeated | 13 | 0.15 | 0.15 | 6.3 | 5.5 | 1.62 | 3.46 | 0.46 | 0.00 | 0.38 | 12.1 | 14494 | 1.00 | 0.86 | 0.27 |
| round 3, held-out | 5 | 0.40 | 0.40 | 6.6 | 5.0 | 1.60 | 4.00 | 1.00 | 0.00 | 0.40 | 14.2 | 15533 | 0.00 | - | 0.26 |

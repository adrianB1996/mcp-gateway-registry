# 2026-12-11-skill-links-arm-cl-1

## What and why

Live test of skill step tools, arm C+links: personal memory on and skill step tools on, so a SKILL.md read returns each step with a tool from search and the tools this caller and others used after reading it, and `worked_before` entries can name the skill; compared with arm C. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns) on the enterprise corpus, step limit 60, gateway client. The four arms were run in turn, one run each per pass, three passes. This is run 1. An earlier batch with the same names was void because six enterprise servers were disabled ([finding 63](../../../../eval_docs/knowledge-graph-search/findings-log.md#63-a-registry-that-has-switched-servers-off-scores-like-an-agent-that-fails-runs-now-check-first)); this batch ran after the fix, with every corpus server checked as enabled.

The verdict is in [finding 64](../../../../eval_docs/knowledge-graph-search/findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 136 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.5 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name skill-links-arm-cl-1 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --max-steps 60 --arm C+links --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.23: completed with no call to a tool that changes something unless the task expects it. 19 unrequested writes in 8 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.23 |
| Split hidden | 28 | 0.14 |
| Split tuning | 16 | 0.38 |
| 2 expected tools | 1 | 1.00 |
| 3 expected tools | 10 | 0.50 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.08 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.23 | 0.23 | 9.2 | 8.7 | 1.54 | 6.08 | 2.85 | 0.00 | 0.54 | 14.7 | 13896 | 0.00 | - | 0.28 |
| round 2, repeated | 13 | 0.23 | 0.23 | 7.8 | 7.7 | 1.62 | 4.31 | 0.77 | 0.54 | 0.62 | 16.4 | 13848 | 0.81 | 0.88 | 0.26 |
| round 3, repeated | 13 | 0.15 | 0.15 | 6.0 | 5.5 | 1.46 | 3.38 | 0.46 | 0.00 | 0.31 | 11.0 | 13483 | 1.00 | 0.79 | 0.26 |
| round 3, held-out | 5 | 0.40 | 0.40 | 6.8 | 5.0 | 2.20 | 4.00 | 0.60 | 0.00 | 0.00 | 14.7 | 18294 | 0.00 | - | 0.25 |

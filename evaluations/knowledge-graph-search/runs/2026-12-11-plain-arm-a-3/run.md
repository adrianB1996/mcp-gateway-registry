# 2026-12-11-plain-arm-a-3

## What and why

Server-level search (arm A): `SEARCH_TOOL_DOCUMENTS_ENABLED=false` and the brain off, so the registry finds tools only through their server's search entry and ranks them by keyword overlap, as before Phase 1a. The agent uses the gateway's current `search_registry` tool, with `use_case`, as in the tool-level runs, so the two differ only in the per-tool search documents. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the enterprise corpus without padding, after the padding was removed. Run 3 of three; it pairs with [skill-links-arm-b-3](../2026-12-11-skill-links-arm-b-3/run.md), tool-level search on the same corpus, and with [scale-5000-arm-a-3](../2026-12-11-scale-5000-arm-a-3/run.md) at 5,000 tools.

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 163 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 13.5 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name plain-arm-a-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --max-steps 60 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --arm A
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.18: completed with no call to a tool that changes something unless the task expects it. 18 unrequested writes in 9 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.18 |
| Split hidden | 28 | 0.14 |
| Split tuning | 16 | 0.25 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.50 |
| 4 expected tools | 3 | 1.00 |
| 5 expected tools | 26 | 0.00 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.15 | 0.15 | 7.2 | 6.5 | 1.77 | 4.08 | 1.08 | 0.23 | 0.46 | 15.9 | 15252 | 0.00 | - | 0.19 |
| round 2, repeated | 13 | 0.15 | 0.15 | 7.3 | 6.0 | 1.92 | 3.85 | 0.46 | 0.23 | 0.46 | 15.1 | 16919 | 0.00 | - | 0.19 |
| round 3, repeated | 13 | 0.23 | 0.23 | 6.1 | 6.7 | 1.77 | 3.08 | 0.77 | 0.00 | 0.38 | 14.6 | 15467 | 0.00 | - | 0.19 |
| round 3, held-out | 5 | 0.20 | 0.20 | 7.2 | 5.0 | 2.00 | 2.80 | 0.20 | 1.20 | 0.20 | 14.9 | 15485 | 0.00 | - | 0.19 |

### Comparisons across the batch

Each task's score is its mean over the arm's three runs (`compare_runs.py ... --also-a ... --also-b ...`). Clean completion gives the same tables: no completed task made an unrequested write. Tool-level runs are the same day's `scale-5000-arm-*` and `skill-links-arm-*` runs.

#### Server-level search (baseline) against tool-level search, unpadded, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-skill-links-arm-b-1 and 2 more, A = 2026-12-11-plain-arm-a-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.197   0.227   +0.030  [-0.038, +0.091]        5      1
expected tools:
  2                                   1   0.333   1.000   +0.667  [+0.667, +0.667]        1      0
  3                                  10   0.500   0.500   +0.000  [+0.000, +0.000]        0      0
  4                                   3   1.000   0.667   -0.333  [-1.000, +0.000]        0      1
  5                                  26   0.013   0.064   +0.051  [+0.000, +0.115]        3      0
  6                                   4   0.000   0.083   +0.083  [+0.000, +0.250]        1      0
round:
  round 1, repeated                  13   0.179   0.179   +0.000  [+0.000, +0.000]        0      0
  round 2, repeated                  13   0.154   0.179   +0.026  [+0.000, +0.077]        1      0
  round 3, held-out                   5   0.267   0.467   +0.200  [+0.000, +0.467]        2      0
  round 3, repeated                  13   0.231   0.231   -0.000  [-0.205, +0.179]        2      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.000  -0.000   -0.000  [-0.205, +0.179]        2      1
```

#### Server-level search (baseline) against tool-level search with memory, unpadded, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-skill-links-arm-c-1 and 2 more, A = 2026-12-11-plain-arm-a-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.197   0.197   +0.000  [-0.061, +0.053]        2      1
expected tools:
  2                                   1   0.333   1.000   +0.667  [+0.667, +0.667]        1      0
  3                                  10   0.500   0.500   +0.000  [+0.000, +0.000]        0      0
  4                                   3   1.000   0.667   -0.333  [-1.000, +0.000]        0      1
  5                                  26   0.013   0.013   +0.000  [+0.000, +0.000]        0      0
  6                                   4   0.000   0.083   +0.083  [+0.000, +0.250]        1      0
round:
  round 1, repeated                  13   0.179   0.205   +0.026  [+0.000, +0.077]        1      0
  round 2, repeated                  13   0.154   0.154   +0.000  [+0.000, +0.000]        0      0
  round 3, held-out                   5   0.267   0.400   +0.133  [+0.000, +0.400]        1      0
  round 3, repeated                  13   0.231   0.154   -0.077  [-0.231, +0.000]        0      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.026  -0.077   -0.103  [-0.282, +0.000]        0      2
```

#### Server-level search (baseline) against tool-level search with memory and skill links, unpadded, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-skill-links-arm-cl-1 and 2 more, A = 2026-12-11-plain-arm-a-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.197   0.227   +0.030  [-0.038, +0.091]        6      1
expected tools:
  2                                   1   0.333   1.000   +0.667  [+0.667, +0.667]        1      0
  3                                  10   0.500   0.500   +0.000  [+0.000, +0.000]        0      0
  4                                   3   1.000   0.667   -0.333  [-1.000, +0.000]        0      1
  5                                  26   0.013   0.064   +0.051  [+0.013, +0.103]        4      0
  6                                   4   0.000   0.083   +0.083  [+0.000, +0.250]        1      0
round:
  round 1, repeated                  13   0.179   0.205   +0.026  [+0.000, +0.077]        1      0
  round 2, repeated                  13   0.154   0.231   +0.077  [+0.000, +0.154]        3      0
  round 3, held-out                   5   0.267   0.400   +0.133  [+0.000, +0.400]        1      0
  round 3, repeated                  13   0.231   0.179   -0.051  [-0.231, +0.077]        1      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.026  -0.051   -0.077  [-0.256, +0.051]        1      2
```

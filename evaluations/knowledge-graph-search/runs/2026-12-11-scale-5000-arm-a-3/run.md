# 2026-12-11-scale-5000-arm-a-3

## What and why

Server-level search (arm A): `SEARCH_TOOL_DOCUMENTS_ENABLED=false` and the brain off, so the registry finds tools only through their server's search entry and ranks them by keyword overlap, as before Phase 1a. The agent uses the gateway's current `search_registry` tool, with `use_case`, as in the tool-level runs, so the two differ only in the per-tool search documents. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the padded registry. The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`), reloaded for these runs; the security scan again switched off the same 265 padding servers, so the registry showed 2,886 tools, as in the tool-level runs. Run 3 of three, run one after another; it pairs with [scale-5000-arm-b-3](../2026-12-11-scale-5000-arm-b-3/run.md), tool-level search on the same registry.

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 160 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-arm-a-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --max-steps 60 --keep-padding --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --arm A
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.09: completed with no call to a tool that changes something unless the task expects it. 29 unrequested writes in 13 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.09 |
| Split hidden | 28 | 0.11 |
| Split tuning | 16 | 0.06 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.20 |
| 4 expected tools | 3 | 0.33 |
| 5 expected tools | 26 | 0.04 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.00 | 0.00 | 7.1 | - | 2.85 | 3.08 | 1.23 | 0.00 | 1.00 | 15.9 | 18752 | 0.00 | - | 0.26 |
| round 2, repeated | 13 | 0.15 | 0.15 | 7.5 | 9.0 | 2.69 | 3.46 | 0.54 | 0.00 | 0.31 | 18.0 | 19583 | 0.00 | - | 0.26 |
| round 3, repeated | 13 | 0.15 | 0.15 | 7.2 | 8.0 | 2.54 | 3.38 | 1.08 | 0.00 | 0.62 | 17.8 | 19019 | 0.00 | - | 0.26 |
| round 3, held-out | 5 | 0.00 | 0.00 | 7.0 | - | 3.20 | 3.00 | 1.60 | 0.00 | 0.80 | 23.8 | 23480 | 0.00 | - | 0.25 |

### Comparisons across the batch

Each task's score is its mean over the arm's three runs (`compare_runs.py ... --also-a ... --also-b ...`). Clean completion gives the same tables: no completed task made an unrequested write. Tool-level runs are the same day's `scale-5000-arm-*` and `skill-links-arm-*` runs.

#### Server-level search (baseline) against tool-level search, at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-b-1 and 2 more, A = 2026-12-11-scale-5000-arm-a-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.083   0.129   +0.045  [-0.030, +0.129]        5      2
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.133   0.267   +0.133  [-0.133, +0.400]        3      1
  4                                   3   0.444   0.667   +0.222  [-0.667, +1.000]        2      1
  5                                  26   0.038   0.038   +0.000  [+0.000, +0.000]        0      0
  6                                   4   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.051   0.154   +0.103  [+0.000, +0.256]        2      0
  round 2, repeated                  13   0.128   0.154   +0.026  [-0.154, +0.231]        1      1
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.103   0.128   +0.026  [-0.128, +0.179]        2      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.103   0.026   -0.077  [-0.256, +0.051]        1      2
```

#### Server-level search (baseline) against tool-level search with memory, at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-c-1 and 2 more, A = 2026-12-11-scale-5000-arm-a-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.083   0.106   +0.023  [-0.045, +0.091]        5      2
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.133   0.200   +0.067  [-0.167, +0.333]        2      1
  4                                   3   0.444   0.444   +0.000  [-0.667, +0.333]        2      1
  5                                  26   0.038   0.051   +0.013  [+0.000, +0.038]        1      0
  6                                   4   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.051   0.154   +0.103  [+0.000, +0.256]        2      0
  round 2, repeated                  13   0.128   0.128   +0.000  [-0.128, +0.103]        2      1
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.103   0.077   -0.026  [-0.154, +0.077]        1      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.103  -0.026   -0.128  [-0.359, +0.051]        1      2
```

#### Server-level search (baseline) against tool-level search with memory and skill links, at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-cl-1 and 2 more, A = 2026-12-11-scale-5000-arm-a-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.083   0.144   +0.061  [-0.015, +0.144]        8      2
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.133   0.233   +0.100  [-0.133, +0.367]        3      1
  4                                   3   0.444   0.667   +0.222  [-0.667, +1.000]        2      1
  5                                  26   0.038   0.064   +0.026  [+0.000, +0.064]        2      0
  6                                   4   0.000   0.083   +0.083  [+0.000, +0.250]        1      0
round:
  round 1, repeated                  13   0.051   0.154   +0.103  [+0.000, +0.256]        2      0
  round 2, repeated                  13   0.128   0.205   +0.077  [-0.103, +0.282]        3      1
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.103   0.128   +0.026  [-0.128, +0.154]        3      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.103   0.026   -0.077  [-0.282, +0.103]        2      2
```

#### Server-level search unpadded (baseline) against server-level search at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-a-1 and 2 more, A = 2026-12-11-plain-arm-a-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.197   0.083   -0.114  [-0.220, -0.015]        1     10
expected tools:
  2                                   1   0.333   0.000   -0.333  [-0.333, -0.333]        0      1
  3                                  10   0.500   0.133   -0.367  [-0.633, -0.133]        0      5
  4                                   3   1.000   0.444   -0.556  [-1.000, -0.333]        0      3
  5                                  26   0.013   0.038   +0.026  [-0.038, +0.115]        1      1
  6                                   4   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.179   0.051   -0.128  [-0.308, +0.000]        0      3
  round 2, repeated                  13   0.154   0.128   -0.026  [-0.256, +0.205]        1      2
  round 3, held-out                   5   0.267   0.000   -0.267  [-0.667, +0.000]        0      2
  round 3, repeated                  13   0.231   0.103   -0.128  [-0.308, +0.000]        0      3
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13  -0.128  -0.128   -0.000  [-0.077, +0.077]        1      1
```

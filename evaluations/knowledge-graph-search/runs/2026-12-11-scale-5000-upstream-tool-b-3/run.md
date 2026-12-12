# 2026-12-11-scale-5000-upstream-tool-b-3

## What and why

The original `search_registry` tool with tool-level search, at enterprise scale: upstream's tool, without `use_case`, served by the same gateway image as [scale-5000-upstream-tool-1](../2026-12-11-scale-5000-upstream-tool-1/run.md), with per-tool search documents on (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`) and the brain off. The agent set `use_case` on none of its searches. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, on the enterprise corpus padded to 5,006 tools (`build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval`, SHA-256 `4ecececb3f44...`), with the padding and scan state of the long-flow runs before it: 266 padding servers off (254 filler, 12 `audiencelab` copies), 2,878 tools visible. Run 3 of three; it pairs with [scale-5000-arm-b-3](../2026-12-11-scale-5000-arm-b-3/run.md), the same search with the current tool. The verdict is in [finding 66](../../../../eval_docs/knowledge-graph-search/findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 176 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8657202b5fff` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 14.2 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-upstream-tool-b-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date 2026-12-11 --max-steps 60 --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --arm B-upstream-tool
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.14: completed with no call to a tool that changes something unless the task expects it. 48 unrequested writes in 14 task runs.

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
| round 1, repeated | 13 | 0.23 | 0.23 | 10.5 | 9.7 | 2.00 | 5.31 | 2.46 | 0.08 | 1.92 | 15.8 | 15640 | 0.00 | - | 0.58 |
| round 2, repeated | 13 | 0.08 | 0.08 | 6.7 | 7.0 | 2.23 | 2.85 | 0.46 | 0.08 | 0.38 | 15.1 | 16664 | 0.00 | - | 0.58 |
| round 3, repeated | 13 | 0.15 | 0.15 | 6.4 | 7.5 | 1.77 | 3.23 | 1.08 | 0.00 | 0.92 | 14.3 | 15002 | 0.00 | - | 0.58 |
| round 3, held-out | 5 | 0.00 | 0.00 | 11.8 | - | 2.60 | 8.00 | 6.00 | 0.20 | 1.20 | 19.1 | 19982 | 0.00 | - | 0.61 |

### Comparisons across the batch

Each task's score is its mean over the arm's three runs, paired over the 44 tasks with a 95% bootstrap interval (seed 0), from `compare_runs.py <A-1> <B-1> --also-a <A-2> --also-a <A-3> --also-b <B-2> --also-b <B-3> --metric <score>`. Needed tools called is the share of a task's expected tools the run called (`--metric needed_tools`). All six arms ran at 5,000 tools on 2026-12-11.

#### The original tool (A) against the current one (B), both with tool-level search, needed tools called

```text
tasks on needed_tools: B = 2026-12-11-scale-5000-arm-b-1 and 2 more, A = 2026-12-11-scale-5000-upstream-tool-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.467   0.515   +0.049  [+0.002, +0.096]       20      8
expected tools:
  2                                   1   0.167   0.500   +0.333  [+0.333, +0.333]        1      0
  3                                  10   0.556   0.589   +0.033  [-0.078, +0.144]        3      2
  4                                   3   0.917   0.917   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.387   0.446   +0.059  [+0.000, +0.120]       14      5
  6                                   4   0.500   0.486   -0.014  [-0.111, +0.056]        2      1
round:
  round 1, repeated                  13   0.452   0.545   +0.093  [+0.004, +0.181]        8      1
  round 2, repeated                  13   0.503   0.526   +0.023  [-0.072, +0.123]        5      4
  round 3, held-out                   5   0.378   0.489   +0.111  [-0.013, +0.244]        3      1
  round 3, repeated                  13   0.480   0.486   +0.006  [-0.055, +0.061]        4      2
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.093   0.006   -0.087  [-0.181, +0.007]        3      8
```

#### The original tool (A) against the current one (B), both with tool-level search, completion

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-b-1 and 2 more, A = 2026-12-11-scale-5000-upstream-tool-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.136   0.129   -0.008  [-0.061, +0.053]        1      3
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.300   0.267   -0.033  [-0.100, +0.000]        0      1
  4                                   3   0.778   0.667   -0.111  [-0.333, +0.000]        0      1
  5                                  26   0.026   0.038   +0.013  [-0.077, +0.115]        1      1
  6                                   4   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.205   0.154   -0.051  [-0.154, +0.000]        0      1
  round 2, repeated                  13   0.077   0.154   +0.077  [+0.000, +0.231]        1      0
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.179   0.128   -0.051  [-0.128, +0.000]        0      2
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13  -0.051  -0.051   -0.000  [-0.103, +0.128]        1      2
```

#### The original tool (A) against the current one (B), both with server-level search, needed tools called

```text
tasks on needed_tools: B = 2026-12-11-scale-5000-arm-a-1 and 2 more, A = 2026-12-11-scale-5000-upstream-tool-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.429   0.446   +0.017  [-0.023, +0.058]       14      9
expected tools:
  2                                   1   0.167   0.167   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.511   0.522   +0.011  [-0.111, +0.133]        2      2
  4                                   3   0.722   0.750   +0.028  [-0.083, +0.167]        1      1
  5                                  26   0.395   0.408   +0.013  [-0.026, +0.051]       10      4
  6                                   4   0.292   0.347   +0.056  [-0.083, +0.278]        1      2
round:
  round 1, repeated                  13   0.371   0.417   +0.047  [-0.035, +0.133]        5      4
  round 2, repeated                  13   0.528   0.526   -0.002  [-0.056, +0.046]        3      2
  round 3, held-out                   5   0.318   0.280   -0.038  [-0.171, +0.069]        1      2
  round 3, repeated                  13   0.431   0.459   +0.027  [-0.054, +0.110]        5      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.047   0.027   -0.019  [-0.145, +0.117]        6      6
```

#### The original tool (A) against the current one (B), both with server-level search, completion

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-a-1 and 2 more, A = 2026-12-11-scale-5000-upstream-tool-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.083   0.083   -0.000  [-0.068, +0.068]        2      2
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.233   0.133   -0.100  [-0.300, +0.000]        0      1
  4                                   3   0.444   0.444   -0.000  [-0.333, +0.333]        1      1
  5                                  26   0.000   0.038   +0.038  [+0.000, +0.115]        1      0
  6                                   4   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.077   0.051   -0.026  [-0.077, +0.000]        0      1
  round 2, repeated                  13   0.051   0.128   +0.077  [+0.000, +0.231]        1      0
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.154   0.103   -0.051  [-0.231, +0.077]        1      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13  -0.026  -0.051   -0.026  [-0.231, +0.154]        1      1
```

#### Upstream as shipped, the original tool with server-level search (A), against the current tool with tool-level search (B), needed tools called

```text
tasks on needed_tools: B = 2026-12-11-scale-5000-arm-b-1 and 2 more, A = 2026-12-11-scale-5000-upstream-tool-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.429   0.515   +0.086  [+0.029, +0.146]       22     12
expected tools:
  2                                   1   0.167   0.500   +0.333  [+0.333, +0.333]        1      0
  3                                  10   0.511   0.589   +0.078  [-0.067, +0.222]        5      3
  4                                   3   0.722   0.917   +0.194  [+0.000, +0.583]        1      0
  5                                  26   0.395   0.446   +0.051  [-0.003, +0.108]       12      8
  6                                   4   0.292   0.486   +0.194  [+0.000, +0.389]        3      1
round:
  round 1, repeated                  13   0.371   0.545   +0.174  [+0.087, +0.256]       10      1
  round 2, repeated                  13   0.528   0.526   -0.002  [-0.106, +0.120]        3      7
  round 3, held-out                   5   0.318   0.489   +0.171  [+0.036, +0.307]        4      1
  round 3, repeated                  13   0.431   0.486   +0.055  [-0.036, +0.157]        5      3
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.174   0.055   -0.120  [-0.236, +0.005]        3      8
```

#### Upstream as shipped, the original tool with server-level search (A), against the current tool with tool-level search (B), completion

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-b-1 and 2 more, A = 2026-12-11-scale-5000-upstream-tool-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.083   0.129   +0.045  [-0.030, +0.136]        4      3
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.233   0.267   +0.033  [-0.200, +0.300]        2      2
  4                                   3   0.444   0.667   +0.222  [-0.333, +1.000]        1      1
  5                                  26   0.000   0.038   +0.038  [+0.000, +0.115]        1      0
  6                                   4   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.077   0.154   +0.077  [+0.000, +0.231]        1      0
  round 2, repeated                  13   0.051   0.154   +0.103  [-0.103, +0.333]        2      1
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.154   0.128   -0.026  [-0.103, +0.051]        1      2
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.077  -0.026   -0.103  [-0.333, +0.051]        1      2
```

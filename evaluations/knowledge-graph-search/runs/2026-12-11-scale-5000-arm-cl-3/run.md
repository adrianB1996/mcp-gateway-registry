# 2026-12-11-scale-5000-arm-cl-3

## What and why

Look-alike scale test, arm C+links: personal memory and skill step tools on. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, gateway client, on the padded registry. The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`): 2,386 tools on scoped copies of the 28 record servers, the rest filler. The registry's security scan switched off 265 of the 608 padding servers (253 filler, 12 `audiencelab` copies) on YARA matches for export and download tools, false positives on the eval's canned fake servers. This was not overridden, so the registry showed 2,886 tools, including 2,290 of the 2,386 look-alike tools. The arms B, C and C+links were run in turn, three passes; this is run 3. It pairs with [skill-links-arm-cl-3](../2026-12-11-skill-links-arm-cl-3/run.md), the same arm on the unpadded corpus the same day. The batch was paused once, during C-3, which was then run again from the start; the padding stayed registered.

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 155 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 15.2 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-arm-cl-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date 2026-12-11 --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --max-steps 60 --arm C+links --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.16: completed with no call to a tool that changes something unless the task expects it. 16 unrequested writes in 13 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.16 |
| Split hidden | 28 | 0.11 |
| Split tuning | 16 | 0.25 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.30 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.08 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.15 | 0.15 | 7.3 | 7.5 | 2.23 | 3.08 | 0.46 | 0.08 | 0.31 | 15.0 | 17044 | 0.00 | - | 0.63 |
| round 2, repeated | 13 | 0.23 | 0.23 | 8.0 | 11.7 | 2.15 | 4.23 | 0.54 | 0.08 | 0.46 | 17.4 | 17510 | 0.79 | 0.82 | 0.62 |
| round 3, repeated | 13 | 0.15 | 0.15 | 6.0 | 7.0 | 1.46 | 3.23 | 0.69 | 0.08 | 0.31 | 12.0 | 14054 | 0.95 | 0.89 | 0.66 |
| round 3, held-out | 5 | 0.00 | 0.00 | 6.0 | - | 2.60 | 2.80 | 0.80 | 0.00 | 0.40 | 14.5 | 19743 | 0.00 | - | 0.60 |

### Comparisons across the batch

Each task's score is its mean over the arm's three runs (`compare_runs.py ... --also-a ... --also-b ...`). Clean completion gives the same tables: no completed task made an unrequested write. The unpadded runs are the same day's `skill-links-arm-*` runs; `compare_runs.py` warns that the corpus files differ, which is the point of the comparison.

#### B (baseline) against C, at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-c-1 and 2 more, A = 2026-12-11-scale-5000-arm-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.129   0.106   -0.023  [-0.076, +0.015]        1      2
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.267   0.200   -0.067  [-0.200, +0.000]        0      1
  4                                   3   0.667   0.444   -0.222  [-0.667, +0.000]        0      1
  5                                  26   0.038   0.051   +0.013  [+0.000, +0.038]        1      0
  6                                   4   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.154   0.154   +0.000  [+0.000, +0.000]        0      0
  round 2, repeated                  13   0.154   0.128   -0.026  [-0.154, +0.077]        1      1
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.128   0.077   -0.051  [-0.154, +0.000]        0      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.000  -0.051   -0.051  [-0.154, +0.000]        0      1
```

#### C (baseline) against C+links, at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-cl-1 and 2 more, A = 2026-12-11-scale-5000-arm-c-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.106   0.144   +0.038  [+0.008, +0.076]        4      0
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.200   0.233   +0.033  [+0.000, +0.100]        1      0
  4                                   3   0.444   0.667   +0.222  [+0.000, +0.667]        1      0
  5                                  26   0.051   0.064   +0.013  [+0.000, +0.038]        1      0
  6                                   4   0.000   0.083   +0.083  [+0.000, +0.250]        1      0
round:
  round 1, repeated                  13   0.154   0.154   +0.000  [+0.000, +0.000]        0      0
  round 2, repeated                  13   0.128   0.205   +0.077  [+0.000, +0.205]        2      0
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.077   0.128   +0.051  [+0.000, +0.128]        2      0
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.000   0.051   +0.051  [+0.000, +0.128]        2      0
```

#### B (baseline) against C+links, at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-cl-1 and 2 more, A = 2026-12-11-scale-5000-arm-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.129   0.144   +0.015  [-0.015, +0.045]        3      1
expected tools:
  2                                   1   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.267   0.233   -0.033  [-0.100, +0.000]        0      1
  4                                   3   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.038   0.064   +0.026  [+0.000, +0.064]        2      0
  6                                   4   0.000   0.083   +0.083  [+0.000, +0.250]        1      0
round:
  round 1, repeated                  13   0.154   0.154   +0.000  [+0.000, +0.000]        0      0
  round 2, repeated                  13   0.154   0.205   +0.051  [+0.000, +0.128]        2      0
  round 3, held-out                   5   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.128   0.128   +0.000  [-0.077, +0.077]        1      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.000   0.000   +0.000  [-0.077, +0.077]        1      1
```

#### B unpadded (baseline) against B at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-b-1 and 2 more, A = 2026-12-11-skill-links-arm-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.227   0.129   -0.099  [-0.197, +0.000]        1      9
expected tools:
  2                                   1   1.000   0.000   -1.000  [-1.000, -1.000]        0      1
  3                                  10   0.500   0.267   -0.233  [-0.500, +0.000]        0      3
  4                                   3   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.064   0.038   -0.026  [-0.115, +0.090]        1      4
  6                                   4   0.083   0.000   -0.083  [-0.250, +0.000]        0      1
round:
  round 1, repeated                  13   0.179   0.154   -0.026  [-0.077, +0.000]        0      1
  round 2, repeated                  13   0.179   0.154   -0.026  [-0.231, +0.205]        1      2
  round 3, held-out                   5   0.467   0.000   -0.467  [-0.867, -0.067]        0      3
  round 3, repeated                  13   0.231   0.128   -0.103  [-0.231, +0.000]        0      3
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13  -0.026  -0.103   -0.077  [-0.205, +0.051]        1      3
```

#### C unpadded (baseline) against C at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-c-1 and 2 more, A = 2026-12-11-skill-links-arm-c-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.197   0.106   -0.091  [-0.197, +0.008]        2      7
expected tools:
  2                                   1   1.000   0.000   -1.000  [-1.000, -1.000]        0      1
  3                                  10   0.500   0.200   -0.300  [-0.600, +0.000]        0      3
  4                                   3   0.667   0.444   -0.222  [-0.667, +0.000]        0      1
  5                                  26   0.013   0.051   +0.038  [-0.026, +0.128]        2      1
  6                                   4   0.083   0.000   -0.083  [-0.250, +0.000]        0      1
round:
  round 1, repeated                  13   0.205   0.154   -0.051  [-0.128, +0.000]        0      2
  round 2, repeated                  13   0.154   0.128   -0.026  [-0.256, +0.205]        2      2
  round 3, held-out                   5   0.400   0.000   -0.400  [-0.800, +0.000]        0      2
  round 3, repeated                  13   0.154   0.077   -0.077  [-0.231, +0.000]        0      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13  -0.051  -0.077   -0.026  [-0.205, +0.103]        2      1
```

#### C+links unpadded (baseline) against C+links at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-scale-5000-arm-cl-1 and 2 more, A = 2026-12-11-skill-links-arm-cl-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.227   0.144   -0.083  [-0.182, +0.000]        2      6
expected tools:
  2                                   1   1.000   0.000   -1.000  [-1.000, -1.000]        0      1
  3                                  10   0.500   0.233   -0.267  [-0.533, +0.000]        0      3
  4                                   3   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.064   0.064   +0.000  [-0.077, +0.077]        2      2
  6                                   4   0.083   0.083   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.205   0.154   -0.051  [-0.154, +0.000]        0      1
  round 2, repeated                  13   0.231   0.205   -0.026  [-0.231, +0.154]        2      2
  round 3, held-out                   5   0.400   0.000   -0.400  [-0.800, +0.000]        0      2
  round 3, repeated                  13   0.179   0.128   -0.051  [-0.154, +0.000]        0      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13  -0.051  -0.051   -0.000  [-0.154, +0.154]        1      1
```

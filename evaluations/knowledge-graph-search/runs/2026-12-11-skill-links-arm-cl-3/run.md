# 2026-12-11-skill-links-arm-cl-3

## What and why

Live test of skill step tools, arm C+links: personal memory on and skill step tools on, so a SKILL.md read returns each step with a tool from search and the tools this caller and others used after reading it, and `worked_before` entries can name the skill; compared with arm C. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns) on the enterprise corpus, step limit 60, gateway client. The four arms were run in turn, one run each per pass, three passes. This is run 3. An earlier batch with the same names was void because six enterprise servers were disabled ([finding 63](../../../../eval_docs/knowledge-graph-search/findings-log.md#63-a-registry-that-has-switched-servers-off-scores-like-an-agent-that-fails-runs-now-check-first)); this batch ran after the fix, with every corpus server checked as enabled.

The verdict is in [finding 64](../../../../eval_docs/knowledge-graph-search/findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 144 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 13.9 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name skill-links-arm-cl-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-11 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --max-steps 60 --arm C+links --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.20: completed with no call to a tool that changes something unless the task expects it. 9 unrequested writes in 7 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.20 |
| Split hidden | 28 | 0.18 |
| Split tuning | 16 | 0.25 |
| 2 expected tools | 1 | 1.00 |
| 3 expected tools | 10 | 0.50 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.04 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.15 | 0.15 | 6.9 | 6.0 | 1.54 | 3.92 | 1.08 | 0.00 | 0.23 | 14.2 | 13472 | 0.00 | - | 0.24 |
| round 2, repeated | 13 | 0.23 | 0.23 | 9.1 | 7.3 | 1.23 | 4.54 | 0.77 | 2.00 | 0.38 | 13.7 | 11628 | 0.81 | 0.92 | 0.25 |
| round 3, repeated | 13 | 0.15 | 0.15 | 6.0 | 5.5 | 1.31 | 3.62 | 0.15 | 0.00 | 0.08 | 13.6 | 12791 | 1.00 | 0.82 | 0.25 |
| round 3, held-out | 5 | 0.40 | 0.40 | 6.2 | 5.0 | 1.80 | 3.40 | 0.80 | 0.00 | 0.00 | 13.0 | 14492 | 0.00 | - | 0.23 |

### Comparisons across the batch

Each task's score is its mean over the arm's three runs (`compare_runs.py ... --also-a ... --also-b ...`). Clean completion gives the same tables: no completed task made an unrequested write.

#### B (baseline) against B+links, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-skill-links-arm-bl-1 and 2 more, A = 2026-12-11-skill-links-arm-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.227   0.189   -0.038  [-0.076, -0.008]        0      4
expected tools:
  2                                   1   1.000   1.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.500   0.500   +0.000  [+0.000, +0.000]        0      0
  4                                   3   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.064   0.000   -0.064  [-0.128, -0.013]        0      4
  6                                   4   0.083   0.083   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.179   0.154   -0.026  [-0.077, +0.000]        0      1
  round 2, repeated                  13   0.179   0.154   -0.026  [-0.077, +0.000]        0      1
  round 3, held-out                   5   0.467   0.400   -0.067  [-0.200, +0.000]        0      1
  round 3, repeated                  13   0.231   0.179   -0.051  [-0.154, +0.000]        0      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13  -0.026  -0.051   -0.026  [-0.154, +0.077]        1      1
```

#### C (baseline) against C+links, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-skill-links-arm-cl-1 and 2 more, A = 2026-12-11-skill-links-arm-c-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.197   0.227   +0.030  [+0.000, +0.068]        5      1
expected tools:
  2                                   1   1.000   1.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.500   0.500   +0.000  [+0.000, +0.000]        0      0
  4                                   3   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.013   0.064   +0.051  [+0.013, +0.103]        4      0
  6                                   4   0.083   0.083   +0.000  [-0.250, +0.250]        1      1
round:
  round 1, repeated                  13   0.205   0.205   +0.000  [-0.077, +0.077]        1      1
  round 2, repeated                  13   0.154   0.231   +0.077  [+0.000, +0.154]        3      0
  round 3, held-out                   5   0.400   0.400   +0.000  [+0.000, +0.000]        0      0
  round 3, repeated                  13   0.154   0.179   +0.026  [+0.000, +0.077]        1      0
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.000   0.026   +0.026  [-0.077, +0.154]        1      1
```

#### B (baseline) against C, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-skill-links-arm-c-1 and 2 more, A = 2026-12-11-skill-links-arm-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.227   0.197   -0.030  [-0.076, +0.008]        1      4
expected tools:
  2                                   1   1.000   1.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.500   0.500   +0.000  [+0.000, +0.000]        0      0
  4                                   3   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.064   0.013   -0.051  [-0.115, +0.000]        0      3
  6                                   4   0.083   0.083   +0.000  [-0.250, +0.250]        1      1
round:
  round 1, repeated                  13   0.179   0.205   +0.026  [+0.000, +0.077]        1      0
  round 2, repeated                  13   0.179   0.154   -0.026  [-0.077, +0.000]        0      1
  round 3, held-out                   5   0.467   0.400   -0.067  [-0.200, +0.000]        0      1
  round 3, repeated                  13   0.231   0.154   -0.077  [-0.205, +0.000]        0      2
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.026  -0.077   -0.103  [-0.256, +0.000]        0      2
```

#### B (baseline) against C+links, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-skill-links-arm-cl-1 and 2 more, A = 2026-12-11-skill-links-arm-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  44   0.227   0.227   +0.000  [-0.045, +0.038]        3      2
expected tools:
  2                                   1   1.000   1.000   +0.000  [+0.000, +0.000]        0      0
  3                                  10   0.500   0.500   +0.000  [+0.000, +0.000]        0      0
  4                                   3   0.667   0.667   +0.000  [+0.000, +0.000]        0      0
  5                                  26   0.064   0.064   +0.000  [-0.077, +0.064]        3      2
  6                                   4   0.083   0.083   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  13   0.179   0.205   +0.026  [+0.000, +0.077]        1      0
  round 2, repeated                  13   0.179   0.231   +0.051  [+0.000, +0.128]        2      0
  round 3, held-out                   5   0.467   0.400   -0.067  [-0.200, +0.000]        0      1
  round 3, repeated                  13   0.231   0.179   -0.051  [-0.154, +0.000]        0      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        13   0.026  -0.051   -0.077  [-0.205, +0.000]        0      2
```

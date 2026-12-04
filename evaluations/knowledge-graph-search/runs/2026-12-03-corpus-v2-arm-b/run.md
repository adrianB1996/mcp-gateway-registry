# 2026-12-03-corpus-v2-arm-b

## What and why

Arm B, all 284 tasks and 252 lookups of the extended corpus, with the generic gateway client and the realistic fake servers, against [corpus-v2-arm-a](../2026-12-04-corpus-v2-arm-a/run.md): the same image with tool documents on. Arm B ran first, so the paired comparisons below were added afterwards with `compare_runs.py`. This run is Phase 2's baseline outside the developer-docs domain ([finding 35](../../../../eval_docs/knowledge-graph-search/findings-log.md#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)).

Retrieval NDCG@10 0.932 against 0.867 (+0.065, interval +0.043 to +0.088), top-1 0.897 against 0.762. The gain is in the two categories tool documents serve: tool capability top-1 0.86 against 0.31, and near-duplicate, the real vendors' overlapping tools, 0.80 against 0.40. Completion 0.662 against 0.630 (+0.032, interval -0.004 to +0.067; 18 tasks better, 9 worse), clean completion 0.637 against 0.609 (32 unrequested writes in 22 tasks, against 52 in 31). 73 tasks hit the step limit, 30 of them developer-docs tasks ([finding 36](../../../../eval_docs/knowledge-graph-search/findings-log.md#36-developer-docs-tasks-loop-because-the-fake-servers-answer-documentation-questions-with-records)).

> **Flagged, local only.** The registry's security scan disables `/context7` and `/microsoft-learn` when they are registered. For this run both were switched back on with the registry's admin toggle after registration; no code or configuration changed. See [the eval README](../../../../scripts/brain_eval/README.md#two-real-servers-enabled-after-a-failed-security-scan) and [finding 34](../../../../eval_docs/knowledge-graph-search/findings-log.md#34-the-registrys-security-scan-disables-two-real-widely-used-mcp-servers). The uncommitted file changes in Setup are the run folders themselves.

## Setup

| | |
|---|---|
| Date | 2026-12-03 |
| Code | `feat/brain-phase1-improved-search` at `64c36d82`, with 1 uncommitted file changes |
| Corpus | core, SHA-256 `44e90c7c9a8c...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | retrieval 0.5 min, tasks 154.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name corpus-v2-arm-b --arm B --skip-load
```

## Results

### Retrieval

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| near-duplicate | 30 | 0.80 | 0.90 | 0.97 | 0.87 |
| server-purpose | 36 | 0.81 | 0.89 | 0.94 | 0.87 |
| skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| tool-capability | 36 | 0.86 | 0.90 | 0.94 | 0.90 |
| tool-name | 117 | 0.95 | 0.95 | 0.96 | 0.95 |

Collision ladder top-1: level 1: 0.95, level 5: 0.85, level 10: 0.80.

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 284 task runs, 73 hit an error or limit.

Clean completion 0.64: completed with no call to a tool that changes something unless the task expects it. 32 unrequested writes in 22 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 284 | 0.66 |
| Split hidden | 176 | 0.62 |
| Split tuning | 108 | 0.73 |
| 1 expected tools | 139 | 0.83 |
| 2 expected tools | 96 | 0.65 |
| 3 expected tools | 49 | 0.22 |
| Group amer | 18 | 0.67 |
| Group emea | 18 | 0.67 |

### Comparisons against arm A

Added after the run with `compare_runs.py`, arm A as the baseline.

```text
retrieval on ndcg: B = 2026-12-03-corpus-v2-arm-b, A = 2026-12-04-corpus-v2-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     252   0.867   0.932   +0.065  [+0.043, +0.088]       40      5
category:
  near-duplicate         30   0.663   0.895   +0.232  [+0.119, +0.352]       14      3
  server-purpose         36   0.889   0.889   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.977   0.977   +0.000  [+0.000, +0.000]        0      0
  tool-capability        36   0.671   0.899   +0.228  [+0.141, +0.308]       23      2
  tool-name             117   0.942   0.953   +0.011  [+0.000, +0.023]        3      0
```

```text
retrieval on hit_at_1: B = 2026-12-03-corpus-v2-arm-b, A = 2026-12-04-corpus-v2-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     252   0.762   0.897   +0.135  [+0.091, +0.182]       37      3
category:
  near-duplicate         30   0.400   0.800   +0.400  [+0.200, +0.600]       13      1
  server-purpose         36   0.806   0.806   +0.000  [+0.000, +0.000]        0      0
  skill                  33   0.939   0.939   +0.000  [+0.000, +0.000]        0      0
  tool-capability        36   0.306   0.861   +0.556  [+0.361, +0.750]       22      2
  tool-name             117   0.932   0.949   +0.017  [+0.000, +0.043]        2      0
```

```text
tasks on completed: B = 2026-12-03-corpus-v2-arm-b, A = 2026-12-04-corpus-v2-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     284   0.630   0.662   +0.032  [-0.004, +0.067]       18      9
expected tools:
  1                     139   0.791   0.827   +0.036  [-0.014, +0.086]        9      4
  2                      96   0.625   0.646   +0.021  [-0.052, +0.094]        7      5
  3                      49   0.184   0.225   +0.041  [+0.000, +0.102]        2      0
split:
  hidden                176   0.597   0.619   +0.023  [-0.023, +0.068]       11      7
  tuning                108   0.685   0.732   +0.046  [+0.000, +0.102]        7      2
```

```text
tasks on clean_completed: B = 2026-12-03-corpus-v2-arm-b, A = 2026-12-04-corpus-v2-arm-a

slice                     n       A       B    B - A  95% interval       B wins A wins
all                     284   0.609   0.637   +0.028  [-0.011, +0.070]       22     14
expected tools:
  1                     139   0.770   0.806   +0.036  [-0.022, +0.101]       12      7
  2                      96   0.604   0.604   +0.000  [-0.073, +0.073]        7      7
  3                      49   0.163   0.225   +0.061  [+0.000, +0.143]        3      0
split:
  hidden                176   0.580   0.591   +0.011  [-0.045, +0.062]       13     11
  tuning                108   0.657   0.713   +0.056  [+0.000, +0.120]        9      3
```

### Slices

Completion by goal history and domain, paired bootstrap with 4,000 resamples, B wins / A wins. "Seen goal" means the goal's first two phrasings are tuning tasks. The rows without developer-docs were chosen after seeing its loops, so they are descriptive only.

```text
all                                n=284  A 0.630  B 0.662  B-A +0.032 [-0.004, +0.067]  18/9
hidden, seen goal                  n= 92  A 0.630  B 0.674  B-A +0.043 [-0.011, +0.109]  6/2
hidden, seen goal, multi-step      n= 56  A 0.571  B 0.589  B-A +0.018 [-0.054, +0.107]  3/2
hidden, unseen goal                n= 84  A 0.560  B 0.560  B-A +0.000 [-0.071, +0.071]  5/5
domain billing                     n= 36  A 0.528  B 0.667  B-A +0.139 [+0.000, +0.278]  6/1
domain developer-docs              n= 32  A 0.781  B 0.750  B-A -0.031 [-0.156, +0.062]  1/2
domain engineering                 n= 18  A 0.778  B 0.833  B-A +0.056 [-0.111, +0.222]  2/1
domain finance                     n= 22  A 0.682  B 0.682  B-A +0.000 [+0.000, +0.000]  0/0
domain hr                          n= 22  A 0.409  B 0.455  B-A +0.045 [-0.091, +0.227]  2/1
domain it                          n= 20  A 0.650  B 0.650  B-A +0.000 [+0.000, +0.000]  0/0
domain legal                       n= 22  A 0.682  B 0.636  B-A -0.045 [-0.136, +0.000]  0/1
domain marketing                   n= 18  A 0.333  B 0.278  B-A -0.056 [-0.167, +0.000]  0/1
domain sales                       n= 20  A 0.850  B 0.850  B-A +0.000 [-0.150, +0.150]  1/1
domain supply                      n= 20  A 0.800  B 0.950  B-A +0.150 [+0.000, +0.300]  3/0
domain support                     n= 20  A 0.800  B 0.800  B-A +0.000 [-0.150, +0.150]  1/1
domain workspace                   n= 34  A 0.412  B 0.471  B-A +0.059 [+0.000, +0.147]  2/0
A limit/error 86 skills read 44 mean steps 3.4 {'GraphRecursionError: Recursion limit of ': 86}
B limit/error 73 skills read 42 mean steps 3.6 {'GraphRecursionError: Recursion limit of ': 73}
--- without developer-docs
all but docs                       n=252  A 0.611  B 0.651  B-A +0.040 [+0.004, +0.075]  17/7
hidden seen multi-step, no docs    n= 45  A 0.578  B 0.578  B-A +0.000 [-0.089, +0.089]  2/2
docs, seen multi-step hidden       n= 11  A 0.545  B 0.636  B-A +0.091 [+0.000, +0.273]  1/0
A loops outside docs 56 of 252 unrequested writes 52
B loops outside docs 43 of 252 unrequested writes 32
```

Before the two real servers were enabled, arm B's retrieval on this corpus scored near-duplicate top-1 0.53 (NDCG@10 0.59, recall 0.63) and server-purpose top-1 0.78; that run was discarded, not filed.

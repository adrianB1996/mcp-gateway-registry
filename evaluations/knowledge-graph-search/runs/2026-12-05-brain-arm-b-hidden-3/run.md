# 2026-12-05-brain-arm-b-hidden-3

## What and why

Third arm B run for Phase 2's comparison, hidden half only, with the brain switched off (`BRAIN_ENABLED=false`) on the same images, model and settings as the arm C runs. With [docs-text-arm-b](../2026-12-04-docs-text-arm-b/run.md) and [corpus-v2-arm-b](../2026-12-03-corpus-v2-arm-b/run.md) it makes three arm B runs, as [finding 37](../../../../eval_docs/knowledge-graph-search/findings-log.md#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice) asked. corpus-v2-arm-b served different developer-docs fake servers, which 11 of the 56 seen multi-step tasks use; this run matches the arm C runs on all of them.

Against docs-text-arm-b, an identical setup: +0.011 on all 176 hidden tasks (9 won, 7 lost) and +0.036 on the 56-task slice (4 won, 2 lost), the run-to-run noise finding 37 described. A first attempt stopped before any task, when the script's check that Ollama holds the model failed once while Ollama unloaded the model after arm C run 3; the retry found it and ran. Verdict: [finding 42](../../../../eval_docs/knowledge-graph-search/findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar).

## Setup

| | |
|---|---|
| Date | 2026-12-05 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 5 uncommitted file changes |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:2cd07ef1dda9` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:8f6ae3ad9b12` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 109.8 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name brain-arm-b-hidden-3 --arm B --split hidden --skip-load --skip-retrieval --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 176 task runs, 41 hit an error or limit.

Clean completion 0.60: completed with no call to a tool that changes something unless the task expects it. 31 unrequested writes in 18 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 176 | 0.61 |
| Split hidden | 176 | 0.61 |
| 1 expected tools | 69 | 0.84 |
| 2 expected tools | 68 | 0.65 |
| 3 expected tools | 39 | 0.15 |
| Group amer | 10 | 0.70 |
| Group emea | 10 | 0.60 |

### Comparison, tasks

```text
tasks on completed: B = brain-arm-b-hidden-3, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.602   0.614   +0.011  [-0.034, +0.057]        9      7
expected tools:
  1                                  69   0.855   0.841   -0.015  [-0.058, +0.029]        1      2
  2                                  68   0.574   0.647   +0.073  [-0.015, +0.162]        7      2
  3                                  39   0.205   0.154   -0.051  [-0.154, +0.051]        1      3
split:
  hidden                            176   0.602   0.614   +0.011  [-0.034, +0.057]        9      7
goal:
  hidden, seen goal                  92   0.620   0.641   +0.022  [-0.033, +0.087]        5      3
  hidden, unseen goal                84   0.583   0.583   +0.000  [-0.059, +0.071]        4      4
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.554   +0.036  [-0.054, +0.125]        4      2
  hidden, seen goal, one step        36   0.778   0.778   +0.000  [-0.083, +0.083]        1      1
```

### Comparison, tasks, clean completed

```text
tasks on clean_completed: B = brain-arm-b-hidden-3, A = 2026-12-04-docs-text-arm-b
Unpaired items left out: 108 only in A, 0 only in B

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                 176   0.591   0.602   +0.011  [-0.034, +0.057]        9      7
expected tools:
  1                                  69   0.841   0.826   -0.015  [-0.058, +0.029]        1      2
  2                                  68   0.559   0.632   +0.073  [-0.015, +0.162]        7      2
  3                                  39   0.205   0.154   -0.051  [-0.154, +0.051]        1      3
split:
  hidden                            176   0.591   0.602   +0.011  [-0.034, +0.057]        9      7
goal:
  hidden, seen goal                  92   0.620   0.641   +0.022  [-0.033, +0.087]        5      3
  hidden, unseen goal                84   0.559   0.559   +0.000  [-0.059, +0.071]        4      4
seen goal:
  hidden, seen goal, multi-step      56   0.518   0.554   +0.036  [-0.054, +0.125]        4      2
  hidden, seen goal, one step        36   0.778   0.778   +0.000  [-0.083, +0.083]        1      1
```

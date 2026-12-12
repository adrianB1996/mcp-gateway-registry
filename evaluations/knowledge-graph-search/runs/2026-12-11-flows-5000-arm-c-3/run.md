# 2026-12-11-flows-5000-arm-c-3

## What and why

Memory at enterprise scale on long cross-server workflows, memory on: brain on (`BRAIN_ENABLED=true`, run with `--memory`), pooled memory (`BRAIN_MAX_FLOWS` 0). The long-flow corpus (`tests/fixtures/brain_eval/corpus-flows.json`, 72 tasks on 29 servers, the tasks of [finding 59](../../../../eval_docs/knowledge-graph-search/findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off)) on a registry padded to 5,000 look-alike tools. The corpus file adds as padding every server of `corpus-enterprise-lookalike-5000.json` (`build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval`) that the flows corpus lacks: 614 servers, among them 238 look-alike copies of 22 flows servers with 1,798 tools, for 5,014 tools in all (SHA-256 `64e12b1f1b30...`). The registry kept the padding loaded for the enterprise scale runs; the security scan switched off 266 padding servers (254 filler, 12 `audiencelab` copies), so it showed 2,886 tools. `audiencelab` itself is enabled despite a failed security scan: a local override, kept out of the code. Tool-level search (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`), skill links off. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60. The six runs alternated memory off and on; run 3 of three, paired with [flows-5000-arm-b-3](../2026-12-11-flows-5000-arm-b-3/run.md). The verdict is in [finding 66](../../../../eval_docs/knowledge-graph-search/findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 172 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `64e12b1f1b30...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 21.7 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-5000-arm-c-3 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date 2026-12-11 --max-steps 60 --corpus /tmp/brain-eval/corpus-flows-enterprise-lookalike-5000.json --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.28: completed with no call to a tool that changes something unless the task expects it. 27 unrequested writes in 13 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.28 |
| Split hidden | 36 | 0.25 |
| Split tuning | 24 | 0.33 |
| 4 expected tools | 27 | 0.48 |
| 5 expected tools | 27 | 0.15 |
| 6 expected tools | 6 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.28 | 0.28 | 10.9 | 10.0 | 2.22 | 6.67 | 1.11 | 0.33 | 0.33 | 22.2 | 18640 | 0.00 | - | 0.65 |
| round 2, repeated | 18 | 0.28 | 0.28 | 10.2 | 8.2 | 1.33 | 7.39 | 2.22 | 0.11 | 0.28 | 15.3 | 13777 | 1.00 | 0.83 | 0.64 |
| round 3, repeated | 18 | 0.28 | 0.28 | 9.1 | 7.6 | 1.61 | 6.22 | 1.33 | 0.11 | 0.67 | 16.9 | 15596 | 0.90 | 0.92 | 0.66 |
| round 3, held-out | 6 | 0.33 | 0.33 | 7.0 | 8.5 | 2.50 | 3.50 | 1.00 | 0.00 | 0.67 | 17.2 | 18066 | 0.33 | 0.60 | 0.64 |

### Comparisons across the batch

Each task's score is its mean over the arm's three runs, paired over the 60 tasks with a 95% bootstrap interval (seed 0). The completion table is `compare_runs.py 2026-12-11-flows-5000-arm-b-1/tasks.json 2026-12-11-flows-5000-arm-c-1/tasks.json --also-a ... --also-b ...`, so A is memory off and B memory on. Clean completion is 0.161 against 0.278 (+0.117, +0.039 to +0.206): one completed run made an unrequested write.

#### Memory off (A) against memory on (B), at 5,000 tools, completion, three runs per arm

```text
tasks on completed: B = 2026-12-11-flows-5000-arm-c-1 and 2 more, A = 2026-12-11-flows-5000-arm-b-1 and 2 more

slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  60   0.161   0.283   +0.122  [+0.044, +0.211]       15      6
expected tools:
  4                                  27   0.247   0.506   +0.259  [+0.123, +0.407]       12      2
  5                                  27   0.111   0.123   +0.012  [-0.074, +0.111]        3      4
  6                                   6   0.000   0.000   +0.000  [+0.000, +0.000]        0      0
round:
  round 1, repeated                  18   0.167   0.204   +0.037  [-0.056, +0.148]        3      2
  round 2, repeated                  18   0.111   0.296   +0.185  [+0.018, +0.352]        7      2
  round 3, held-out                   6   0.333   0.278   -0.056  [-0.167, +0.000]        0      1
  round 3, repeated                  18   0.148   0.352   +0.204  [+0.037, +0.389]        5      1
learning, repeated goals paired by goal (A = B's gain in the first round, B = in the last; B wins = the gain grew):
  gain, round 3 minus round 1        18   0.037   0.204   +0.167  [-0.037, +0.389]        6      3
```

#### The same pairing on the other scores

The look-alike copies are the 238 padding servers named after a flows server; a write is a tool the corpus marks as not read-only, counted once per task run, and unrequested when the task does not expect it. "More / less" counts tasks whose mean went up or down with memory. The first row is `compare_runs.py ... --metric needed_tools`; on that score memory's lead grows from round 1 to round 3 by +0.156 (+0.057 to +0.248; 13 goals up, 3 down), where completion's grows by +0.167 (-0.037 to +0.389).

| Score per task, mean of three runs | Memory off | Memory on | Difference (95% interval) | More / less |
|---|---|---|---|---|
| Needed tools called (share of the expected tools) | 0.566 | 0.640 | +0.074 (+0.024 to +0.125) | 34 / 13 |
| Task runs calling a look-alike copy | 0.372 | 0.328 | -0.044 (-0.128 to +0.039) | 8 / 13 |
| Distinct unrequested writes | 0.561 | 0.428 | -0.133 (-0.300 to +0.017) | 10 / 17 |
| Tool calls | 6.28 | 6.54 | +0.26 (-0.51 to +1.09) | 25 / 22 |
| Steps | 10.30 | 10.02 | -0.28 (-1.16 to +0.63) | 22 / 32 |

#### Against the same tasks without padding

The unpadded runs are [finding 59's](../../../../eval_docs/knowledge-graph-search/findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off) `2026-12-10-flows-sentence-arm-*` runs. They ran a day earlier on older images, so this comparison is indicative only; `compare_runs.py` warns that the corpus files differ.

```text
memory off, unpadded (A) against 5,000 tools (B), completion:
slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  60   0.239   0.161   -0.078  [-0.178, +0.022]       11     19
memory on, unpadded (A) against 5,000 tools (B), completion:
slice                                 n       A       B    B - A  95% interval       B wins A wins
all                                  60   0.406   0.283   -0.122  [-0.250, +0.000]       12     20
```

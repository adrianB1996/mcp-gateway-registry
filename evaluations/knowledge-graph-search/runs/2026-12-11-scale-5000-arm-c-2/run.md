# 2026-12-11-scale-5000-arm-c-2

## What and why

Look-alike scale test, arm C: personal memory on. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60, gateway client, on the padded registry. The corpus is the enterprise corpus padded to 5,006 tools with `build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval` (SHA-256 `4ecececb3f44...`): 2,386 tools on scoped copies of the 28 record servers, the rest filler. The registry's security scan switched off 265 of the 608 padding servers (253 filler, 12 `audiencelab` copies) on YARA matches for export and download tools, false positives on the eval's canned fake servers. This was not overridden, so the registry showed 2,886 tools, including 2,290 of the 2,386 look-alike tools. The arms B, C and C+links were run in turn, three passes; this is run 2. It pairs with [skill-links-arm-c-2](../2026-12-11-skill-links-arm-c-2/run.md), the same arm on the unpadded corpus the same day. The batch was paused once, during C-3, which was then run again from the start; the padding stayed registered.

The verdict is in [finding 65](../../../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 151 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `4ecececb3f44...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 15.0 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name scale-5000-arm-c-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date 2026-12-11 --corpus /tmp/brain-eval/corpus-enterprise-lookalike-5000.json --max-steps 60 --arm C --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 44 task runs, 0 hit an error or limit.

Clean completion 0.14: completed with no call to a tool that changes something unless the task expects it. 29 unrequested writes in 16 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 44 | 0.14 |
| Split hidden | 28 | 0.07 |
| Split tuning | 16 | 0.25 |
| 2 expected tools | 1 | 0.00 |
| 3 expected tools | 10 | 0.20 |
| 4 expected tools | 3 | 0.67 |
| 5 expected tools | 26 | 0.08 |
| 6 expected tools | 4 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 13 | 0.15 | 0.15 | 7.0 | 7.5 | 2.23 | 3.38 | 0.77 | 0.00 | 0.54 | 15.0 | 17474 | 0.00 | - | 0.65 |
| round 2, repeated | 13 | 0.23 | 0.23 | 7.2 | 10.3 | 1.92 | 4.08 | 0.77 | 0.00 | 0.62 | 16.6 | 16192 | 0.84 | 0.57 | 0.61 |
| round 3, repeated | 13 | 0.08 | 0.08 | 6.4 | 8.0 | 1.62 | 3.54 | 1.38 | 0.00 | 0.77 | 13.3 | 14798 | 1.00 | 0.90 | 0.64 |
| round 3, held-out | 5 | 0.00 | 0.00 | 6.8 | - | 2.40 | 3.40 | 1.20 | 0.00 | 0.80 | 18.2 | 19909 | 0.00 | - | 0.62 |

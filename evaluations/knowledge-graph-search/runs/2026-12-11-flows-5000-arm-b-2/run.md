# 2026-12-11-flows-5000-arm-b-2

## What and why

Memory at enterprise scale on long cross-server workflows, memory off: brain off (`BRAIN_ENABLED=false`). The long-flow corpus (`tests/fixtures/brain_eval/corpus-flows.json`, 72 tasks on 29 servers, the tasks of [finding 59](../../../../eval_docs/knowledge-graph-search/findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off)) on a registry padded to 5,000 look-alike tools. The corpus file adds as padding every server of `corpus-enterprise-lookalike-5000.json` (`build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval`) that the flows corpus lacks: 614 servers, among them 238 look-alike copies of 22 flows servers with 1,798 tools, for 5,014 tools in all (SHA-256 `64e12b1f1b30...`). The registry kept the padding loaded for the enterprise scale runs; the security scan switched off 266 padding servers (254 filler, 12 `audiencelab` copies), so it showed 2,886 tools. `audiencelab` itself is enabled despite a failed security scan: a local override, kept out of the code. Tool-level search (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`), skill links off. Learning-curve run (three rounds, eval-caller-1 to 3 taking turns), step limit 60. The six runs alternated memory off and on; run 2 of three, paired with [flows-5000-arm-c-2](../2026-12-11-flows-5000-arm-c-2/run.md). The verdict is in [finding 66](../../../../eval_docs/knowledge-graph-search/findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little).

## Setup

| | |
|---|---|
| Date | 2026-12-11 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 169 uncommitted file changes |
| Corpus | not in the manifest, SHA-256 `64e12b1f1b30...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:c160ff0da89a` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:0ea71af4615b` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 21.1 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-5000-arm-b-2 --rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date 2026-12-11 --max-steps 60 --corpus /tmp/brain-eval/corpus-flows-enterprise-lookalike-5000.json --arm B
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 60 task runs, 0 hit an error or limit.

Clean completion 0.18: completed with no call to a tool that changes something unless the task expects it. 41 unrequested writes in 21 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 60 | 0.18 |
| Split hidden | 36 | 0.22 |
| Split tuning | 24 | 0.12 |
| 4 expected tools | 27 | 0.33 |
| 5 expected tools | 27 | 0.07 |
| 6 expected tools | 6 | 0.00 |

### Learning curve

Means per task, except medians for time. Additions are the tools the registry added beside a search's results (`worked_before`); "used" means the agent later asked to call one.

| Round | Tasks | Completion | Clean | Steps | Steps per completed | Searches | Calls | Unneeded | Unknown | Writes | Median s | Prompt tokens | Searches with additions | Additions used | Search s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| round 1, repeated | 18 | 0.22 | 0.22 | 10.8 | 8.5 | 2.17 | 5.83 | 1.94 | 0.11 | 0.78 | 21.2 | 18121 | 0.00 | - | 0.64 |
| round 2, repeated | 18 | 0.11 | 0.11 | 11.4 | 10.0 | 1.72 | 7.39 | 2.39 | 0.22 | 0.28 | 19.9 | 15603 | 0.00 | - | 0.59 |
| round 3, repeated | 18 | 0.17 | 0.17 | 8.4 | 10.3 | 2.11 | 4.94 | 1.83 | 0.17 | 1.11 | 17.4 | 18004 | 0.00 | - | 0.61 |
| round 3, held-out | 6 | 0.33 | 0.33 | 7.8 | 9.5 | 2.50 | 4.17 | 0.83 | 0.00 | 0.33 | 17.8 | 17851 | 0.00 | - | 0.59 |

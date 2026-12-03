# 2026-12-03-gateway-realistic-arm-a

## What and why

Arm A, all 222 tasks, with the generic gateway client, after the fake MCP servers were changed to answer like real ones: a read returns records of the server's item type, a write returns a confirmation with a reference ([finding 31](../../../../eval_docs/knowledge-graph-search/findings-log.md#31-the-gateway-client-loops-on-the-fake-servers-empty-answers)). Tool documents were switched off through `extra_env/registry.env` on the Phase 1a image, which gives arm A's search. It replaces [gateway-arm-a-tasks](../2026-11-30-gateway-arm-a-tasks/run.md) as the gateway-client baseline.

Completion 0.644, clean completion 0.626 (0.635 and 0.595 with the empty answers). 41 tasks hit the 25-step limit, against 70; 181 ended with an answer, against 152. The agent fetched a skill on 43 tasks.

## Setup

| | |
|---|---|
| Date | 2026-12-03 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 35 uncommitted file changes |
| Corpus | core, SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 109.4 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name gateway-realistic-arm-a --arm A --skip-retrieval --skip-load
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 222 task runs, 41 hit an error or limit.

Clean completion 0.63: completed with no call to a tool that changes something unless the task expects it. 33 unrequested writes in 25 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.64 |
| Split hidden | 124 | 0.60 |
| Split tuning | 98 | 0.70 |
| 1 expected tools | 126 | 0.79 |
| 2 expected tools | 57 | 0.58 |
| 3 expected tools | 39 | 0.28 |
| Group amer | 18 | 0.50 |
| Group emea | 18 | 0.61 |

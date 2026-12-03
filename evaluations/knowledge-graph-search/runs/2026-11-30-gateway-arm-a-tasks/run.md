# 2026-11-30-gateway-arm-a-tasks

## What and why

Arm A, all 222 tasks, with the eval agent rebuilt as a generic client of the gateway (`--client gateway`): the gateway's own MCP tools and server instructions, a neutral prompt, a 32,768-token context, and `invoke_mcp_tool` as the one stand-in. Tool documents were switched off through `extra_env/registry.env` on the Phase 1a image, which gives arm A's search. See [finding 29](../../../../eval_docs/knowledge-graph-search/findings-log.md#29-improvements-must-come-from-the-gateway-not-the-agent).

Completion 0.635, clean completion 0.595 (43 unrequested writes in 27 tasks). The agent fetched a skill on 43 tasks. 70 tasks hit the step limit, all of them loops. The fake MCP servers answer every call with a bare acknowledgement and no data, and this client, unlike the legacy one, tries to answer the user's question, so it often keeps searching and calling until the 25-step limit; read-only tasks hit it 48% of the time. Treat this run as evidence of that, not as a baseline ([finding 31](../../../../eval_docs/knowledge-graph-search/findings-log.md#31-the-gateway-client-loops-on-the-fake-servers-empty-answers)).

## Setup

| | |
|---|---|
| Date | 2026-11-30 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with 28 uncommitted file changes |
| Corpus | core, SHA-256 `558f349fc283...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 4096, thinking False, task time limit (s) 240, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:5f431b14966c` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:069fc85d5f1d` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 115.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name gateway-arm-a-tasks --arm A --skip-retrieval --skip-load
```

## Results

### Whole tasks

Model `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2`. 222 task runs, 70 hit an error or limit.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.64 |
| Split hidden | 124 | 0.59 |
| Split tuning | 98 | 0.69 |
| 1 expected tools | 126 | 0.80 |
| 2 expected tools | 57 | 0.58 |
| 3 expected tools | 39 | 0.18 |
| Group amer | 18 | 0.56 |
| Group emea | 18 | 0.67 |

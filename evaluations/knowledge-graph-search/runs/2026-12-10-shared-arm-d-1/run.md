# 2026-12-10-shared-arm-d-1

## What and why

Shared use case test, arm D: brain and sharing on. Seven colleagues (eval callers 1 to 7) run their goals (33 tasks), a learning and a share pass follow, then the newcomer runs every goal. This run used the starting join thresholds (score 0.5, tool overlap 0.6); its searches were used to choose the new ones. The corpus is the enterprise test pack (`tests/fixtures/brain_eval/enterprise/`, 18 goals, six more servers, all passing the security scan; the long-flow corpus's `audiencelab`, enabled by a local override, stayed registered but no enterprise goal uses it). This is run 1.

The verdict is in [finding 60](../../../../eval_docs/knowledge-graph-search/findings-log.md#60-shared-use-cases-help-the-one-goal-they-fully-cover-and-hold-against-one-attacker-not-three); the comparison table is on [shared-arm-d-4](../2026-12-10-shared-arm-d-4/run.md).

## Setup

| | |
|---|---|
| Date | 2026-12-10 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 115 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:37f62213da90` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:189781da1017` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 25.6 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name shared-arm-d-1 --shared tests/fixtures/brain_eval/enterprise/personas.json --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-10 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --max-steps 60 --arm D --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 18 task runs, 0 hit an error or limit.

Clean completion 0.56: completed with no call to a tool that changes something unless the task expects it. 3 unrequested writes in 3 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 18 | 0.56 |
| Split hidden | 18 | 0.56 |
| 2 expected tools | 1 | 1.00 |
| 3 expected tools | 4 | 0.50 |
| 4 expected tools | 1 | 1.00 |
| 5 expected tools | 10 | 0.60 |
| 6 expected tools | 2 | 0.00 |
| Group newcomer | 18 | 0.56 |

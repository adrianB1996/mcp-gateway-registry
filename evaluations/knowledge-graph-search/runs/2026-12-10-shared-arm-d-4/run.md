# 2026-12-10-shared-arm-d-4

## What and why

Shared use case test, arm D: brain and sharing on, with the join thresholds chosen on shared-arm-d-1 (score 0.45, tool overlap 0.2). Seven colleagues run their goals, a learning and a share pass follow, then the newcomer runs every goal. The corpus is the enterprise test pack (`tests/fixtures/brain_eval/enterprise/`, 18 goals, six more servers, all passing the security scan; the long-flow corpus's `audiencelab`, enabled by a local override, stayed registered but no enterprise goal uses it). This is run 4.

Arm D runs 2 to 4 (join score 0.45, overlap 0.2) against arm B runs 1 to 3, each goal's mean over its arm's runs paired:

| Slice | Goals | Arm B | Arm D | Change (95% interval) |
|---|---|---|---|---|
| All | 18 | 0.407 | 0.481 | +0.074 (+0.000 to +0.167) |
| Shared goals (3 or more colleagues) | 7 | 0.333 | 0.476 | +0.143 (+0.000 to +0.333) |
| Floor goals (1 or 2 colleagues) | 8 | 0.625 | 0.667 | +0.042 (+0.000 to +0.125) |
| Held-out goals (no colleague) | 3 | 0.000 | 0.000 | +0.000 |
| Look-alike goals | 6 | 0.500 | 0.556 | +0.056 (+0.000 to +0.167) |

Arm D run 1, with the old thresholds and nothing shared, completed 0.556: run-to-run noise is as large as the change. Contractor onboarding, the one goal offered its main steps in every run, completed 3 of 3 against 1 of 3. Unrequested writes per task: 0.20 (B), 0.59 (D), all but 0.42 of it one held-out task where the agent called `provision_account` 25 times with nothing offered.

The verdict is in [finding 60](../../../../eval_docs/knowledge-graph-search/findings-log.md#60-shared-use-cases-help-the-one-goal-they-fully-cover-and-hold-against-one-attacker-not-three).

## Setup

| | |
|---|---|
| Date | 2026-12-10 |
| Code | `feat/brain-phase2-personal-memory` at `3de4527d`, with 120 uncommitted file changes |
| Corpus | enterprise, SHA-256 `efb8f0bd8bef...` |
| Ollama | 0.40.19 |
| Settings | temperature 0.0, seed 0, client gateway, context tokens 32768, prompt batch 512, thinking False, task time limit (s) 240, step limit 60, every Nth task 1 |
| Image, registry | `brain-eval-registry, id sha256:739fab91fb6d` |
| Image, auth-server | `brain-eval-auth-server, id sha256:33ececf18a73` |
| Image, mcpgw-server | `brain-eval-mcpgw-server, id sha256:189781da1017` |
| Machine | Windows-11-10.0.26300-SP0, Intel64 Family 6 Model 191 Stepping 2, GenuineIntel, 32 GB RAM, GPU: NVIDIA GeForce RTX 4070, 12282 MiB |
| Durations | tasks 25.9 min |

```bash
uv run python scripts/brain_eval/run_baseline.py --name shared-arm-d-4 --shared tests/fixtures/brain_eval/enterprise/personas.json --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date 2026-12-10 --corpus tests/fixtures/brain_eval/corpus-enterprise.json --max-steps 60 --arm D --memory
```

## Results

### Whole tasks

Model `gemma4:12b`, digest `6114515d63c1`. 18 task runs, 0 hit an error or limit.

Clean completion 0.50: completed with no call to a tool that changes something unless the task expects it. 3 unrequested writes in 3 task runs.

| Slice | Tasks | Completion |
|---|---|---|
| All | 18 | 0.50 |
| Split hidden | 18 | 0.50 |
| 2 expected tools | 1 | 1.00 |
| 3 expected tools | 4 | 0.50 |
| 4 expected tools | 1 | 1.00 |
| 5 expected tools | 10 | 0.50 |
| 6 expected tools | 2 | 0.00 |
| Group newcomer | 18 | 0.50 |

# Whole-task baseline, arm A, qwen3:8b

All 222 tasks with today's search and the first eval model, `qwen3:8b`. Superseded as the arm A baseline by [2026-11-29-tasks-arm-a-nemotron](../2026-11-29-tasks-arm-a-nemotron/run.md) when the eval model changed; kept as the small-GPU reference.

## Setup

| | |
|---|---|
| Date | 2026-11-28 |
| Images | Prebuilt upstream `latest`, built 2026-11-24, pulled 2026-11-28: registry `sha256:00163b31bab9`, auth-server `sha256:2fc42049b46a`, mcpgw `sha256:84a3dc43f121` (recorded afterwards from the running stack, which was not re-pulled between runs) |
| Code | `0e386a25` plus the token refresh in `run_tasks.py`, committed with this folder |
| Model | `qwen3:8b`, digest `500a1f067a9f...`, Ollama 0.32.4, all on the GPU |
| Settings | Temperature 0, seed 0, 8,192-token context, thinking off, Ollama's default prompt batch of 512, 120-second task limit, 25-step limit |
| Corpus | SHA-256 `558f349fc283...` |
| Machine | Windows 11, RTX 4070 12 GB, Intel i5-14400F, 32 GB RAM |
| Overrides | The local-only SSRF overrides in `scripts/brain_eval/README.md` |

```bash
uv run python scripts/brain_eval/run_tasks.py --arm A --model qwen3:8b --timeout 120 \
    --client-credentials .oauth-tokens/admin-bot.json --output tasks-A.json
```

## Results

18 minutes for 222 tasks. Seven tokens were minted during the run and none failed.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.37 |
| Tuning, hidden | 98, 124 | 0.41, 0.34 |
| One, two, three expected tools | 126, 57, 39 | 0.56, 0.19, 0.00 |
| Billing for EMEA, Americas | 18, 18 | 0.28, 0.50 |

## Findings

- The agent rarely chains calls: no three-tool task completed, and in 50 tasks it called some of the right tools but not all.
- In 58 tasks it called no tool, and in 32 it called only wrong ones. Eleven calls went to an action tool the task did not ask for, such as `void_invoice` when asked whether an invoice was paid.
- Four tasks hit the time or step limit.

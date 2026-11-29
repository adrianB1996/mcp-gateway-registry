# Whole-task baseline, arm A, nemotron-3.5-lightning

All 222 tasks with today's search and the eval model chosen in the [model comparison](../2026-11-29-model-bakeoff/run.md). This is the arm A whole-task baseline that later arms are compared with.

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Images | Prebuilt upstream `latest`, built 2026-11-24, pulled 2026-11-28: registry `sha256:00163b31bab9`, auth-server `sha256:2fc42049b46a`, mcpgw `sha256:84a3dc43f121` (recorded afterwards from the running stack, which was not re-pulled between runs) |
| Code | `0e386a25` plus the runner changes committed with this folder |
| Model | `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2...`, Ollama 0.40.19, about 62% CPU and 38% GPU |
| Settings | Temperature 0, seed 0, 8,192-token context, thinking off, prompt batch 4,096, 240-second task limit, 25-step limit |
| Corpus | SHA-256 `558f349fc283...` |
| Machine | Windows 11, RTX 4070 12 GB, Intel i5-14400F, 32 GB RAM |
| Overrides | The local-only SSRF overrides in `scripts/brain_eval/README.md` |

```bash
uv run python scripts/brain_eval/run_tasks.py --arm A --timeout 240 \
    --client-credentials .oauth-tokens/admin-bot.json --output tasks-A-nemotron.json
```

## Results

60 minutes for 222 tasks, median 13 seconds a task. The runner minted 86 tokens; none was refused.

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.64 |
| Tuning, hidden | 98, 124 | 0.78, 0.53 |
| Hidden, goal seen in tuning or not | 49, 75 | 0.67, 0.44 |
| One, two, three expected tools | 126, 57, 39 | 0.84, 0.49, 0.21 |
| Billing for EMEA, Americas | 18, 18 | 0.56, 0.67 |

Paired against the [`qwen3:8b` run](../2026-11-28-tasks-arm-a-qwen3-8b/run.md) on the same 222 tasks (`compare_runs.py`; this compares models, not search):

| Slice | qwen3:8b | nemotron | Difference | 95% interval | Wins, losses |
|---|---|---|---|---|---|
| All | 0.37 | 0.64 | +0.27 | +0.21 to +0.33 | 65, 5 |
| One tool | 0.56 | 0.84 | +0.28 | +0.19 to +0.37 | 38, 3 |
| Two tools | 0.19 | 0.49 | +0.30 | +0.16 to +0.44 | 19, 2 |
| Three tools | 0.00 | 0.21 | +0.21 | +0.08 to +0.33 | 8, 0 |

## Findings

- Chaining is still the weak point: completion falls from 0.84 with one tool to 0.21 with three. In 49 tasks the agent called some of the right tools but not all.
- The agent almost always acts now: it called no tool in 7 tasks, against 58 for `qwen3:8b`. In 24 tasks it called only wrong tools.
- Thirteen calls went to an action tool the task did not ask for, such as voiding, refunding or locking. A wrong action on a real system is worse than a missed read, so later reports should keep counting these.
- Hidden tasks score lower than tuning tasks (0.53 against 0.78), and hidden tasks whose goal never appears in tuning score lowest (0.44). Arm A learns nothing, so this gap is task difficulty, not memory. It is the baseline the brain's Goal 1 is measured from.
- Billing tasks depend on who asks. Without memory the agent picks a backend that suits the Americas team more often (0.67 against 0.56).

## Problems

- Twelve tasks hit the 25-step limit, and one failed when Ollama could not parse the model's tool call (`ResponseError: XML syntax error`, HTTP 500). They score the calls they made before stopping.
- A first attempt was stopped after three tasks to tune the prompt batch size; this report is from the restart with batch 4,096.

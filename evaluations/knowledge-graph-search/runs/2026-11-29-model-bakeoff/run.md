# Local model comparison

Which local model should the eval agent use? `qwen3:8b` completed 37% of tasks, and much of that gap looked like the model rather than search. Four models were run on the same 45 tasks with today's search, to pick the strongest one this machine runs at a usable speed.

## Setup

| | |
|---|---|
| Dates | 2026-11-28 (`qwen3.6:35b`), 2026-11-29 (the rest) |
| Images | Prebuilt upstream `latest`, built 2026-11-24, pulled 2026-11-28: registry `sha256:00163b31bab9`, auth-server `sha256:2fc42049b46a`, mcpgw `sha256:84a3dc43f121` (recorded afterwards from the running stack, which was not re-pulled between runs) |
| Code | `0e386a25` plus the runner changes committed with this folder |
| Tasks | Every fifth task of the corpus, 45 tasks covering all 11 domains: 25 with one expected tool, 12 with two, 8 with three. `qwen3:8b` scores 0.33 on them against 0.37 on all 222 |
| Settings | Temperature 0, seed 0, 8,192-token context, thinking off, prompt batch 512, 240-second task limit, 25-step limit |
| Corpus | SHA-256 `558f349fc283...` |
| Machine | Windows 11, RTX 4070 12 GB, Intel i5-14400F, 32 GB RAM, Docker stack running |

```bash
uv run python scripts/brain_eval/run_tasks.py --every 5 --model <model> --timeout 240 \
    --client-credentials .oauth-tokens/admin-bot.json --output <model>.json
```

The `qwen3:8b` row comes from the same 45 tasks in [its full run](../2026-11-28-tasks-arm-a-qwen3-8b/report.json), so it ran with a 120-second limit.

## Results

| Model | Ollama | Digest | Size, split | Completion | One, two, three tools | Median per task | 45 tasks |
|---|---|---|---|---|---|---|---|
| `qwen3:8b` | 0.32.4 | `500a1f067a9f` | 5.2 GB, all GPU | 0.33 | 0.52, 0.17, 0.00 | 4 s | 3 min |
| `qwen3.6:35b` (MoE) | 0.32.4 | `a7eb95c53bcf` | 22 GB, 58% CPU | 0.62 | 0.80, 0.67, 0.00 | 27 s | 27 min |
| `nemotron-3.5-lightning:30b` (MoE, 3B active) | 0.40.19 | `e6905fffe2e2` | 25 GB, 62% CPU | 0.69 | 0.88, 0.67, 0.12 | 15 s | 19 min |
| `inkling-2-mini` (26B, 5.4B active) | 0.40.19 | `7a228e6f7e55` | 19 GB, 98% GPU | 0.44 on 16 tasks | | 146 s | stopped |

Paired on the 45 tasks (`compare_runs.py`):

| B against A | B - A | 95% interval | B wins, A wins |
|---|---|---|---|
| `qwen3.6:35b` against `qwen3:8b` | +0.29 | +0.16 to +0.42 | 14, 1 |
| `nemotron-3.5-lightning` against `qwen3:8b` | +0.36 | +0.20 to +0.51 | |
| `nemotron-3.5-lightning` against `qwen3.6:35b` | +0.07 | -0.07 to +0.20 | 6, 3 |

## Decision

`nemotron-3.5-lightning:30b` became the eval model. Both large models beat `qwen3:8b` clearly. Against `qwen3.6:35b` the 45 tasks do not separate them on accuracy, but `nemotron-3.5-lightning` is faster and is the only model that completed any three-tool task.

## Problems

- `inkling-2-mini` was stopped after 16 tasks: about ten times slower than `nemotron-3.5-lightning` and behind both larger models on those tasks (0.44, against 0.62 for `qwen3.6:35b` on the same 16). Its scores come from the run log; no report was written.
- `qwen3.6:35b` ran on Ollama 0.32.4 and `nemotron-3.5-lightning` on 0.40.19, which the two newer models required. The Ollama version may account for some of the speed difference between them.
- The first `qwen3.6:35b` attempt ran no tasks because the task id list had Windows line endings. The report here is from the rerun.

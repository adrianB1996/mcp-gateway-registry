# Prompt batch size for nemotron-3.5-lightning

Can the eval run faster without changing what it measures? Most of a task's time went on reading the prompt. This run tests a larger Ollama prompt batch (`num_batch`).

## Setup

| | |
|---|---|
| Date | 2026-11-29 |
| Images | Prebuilt upstream `latest`, built 2026-11-24, pulled 2026-11-28: registry `sha256:00163b31bab9`, auth-server `sha256:2fc42049b46a`, mcpgw `sha256:84a3dc43f121` (recorded afterwards from the running stack, which was not re-pulled between runs) |
| Code | `0e386a25` plus `OLLAMA_NUM_BATCH` in `agents/agent.py`, committed with this folder |
| Model | `nemotron-3.5-lightning:30b`, digest `e6905fffe2e2...`, Ollama 0.40.19, 63% CPU and 37% GPU |
| Tasks | The same 45 tasks as the [model comparison](../2026-11-29-model-bakeoff/run.md) (`--every 5`) |
| Settings | As the comparison, with prompt batch 4,096 instead of 512 |

Prompt speed was measured first with fresh 3,200-token prompts (no cache hits), two requests per setting after a warm-up:

| `num_batch` | Prompt tokens a second |
|---|---|
| 512 (Ollama's default) | 391 |
| 1,024 | 625 |
| 2,048 | 1,028 |
| 4,096 | 1,625 |
| 8,192 | 1,555 |

Generation stayed at 41 to 43 tokens a second. Then the 45 tasks:

```bash
uv run python scripts/brain_eval/run_tasks.py --every 5 --timeout 240 \
    --client-credentials .oauth-tokens/admin-bot.json --output quick-nemotron-batch4096.json
```

## Results

| Prompt batch | Completion | Median per task | Mean per task | 45 tasks |
|---|---|---|---|---|
| 512 ([comparison run](../2026-11-29-model-bakeoff/nemotron-3.5-lightning-30b.json)) | 0.69 | 15.4 s | 25.7 s | 19.3 min |
| 4,096 (this run) | 0.67 | 13.6 s | 15.7 s | 11.8 min |

44 of 45 tasks had the same outcome; one task completed at 512 and not at 4,096. Batch size changes the order of floating-point sums, so a rare flip is expected.

## Decision

The agent now asks for batches of 4,096. A model larger than the GPU streams its RAM-resident weights across PCIe once per batch, so larger batches read prompts about four times faster. Runs went 1.6 times faster overall, because generation now takes most of the time.

## Problems

- The first load at `num_batch` 1,024 crashed `llama-server` (Windows status `0xc0000409`). The retry loaded and every later load worked.

# Merge request summary (draft)

Kept current as the work goes on; the final merge request description is written from this. Updated 2026-11-29: Phase 0 done, arm A re-run on the merged Phase 1 base.

## Branch

`feat/brain-eval`, based on upstream `main`. It supersedes `feat/brain-eval-task-runner`.

## Title

Knowledge-graph search: Phase 0 eval tooling and baselines

## Summary

Builds the evaluation that every later phase of the knowledge-graph search plan is measured with, and records today's search as the baseline (arm A). Nothing in the registry's runtime changes; the work is in `scripts/brain_eval/`, the eval agent in `agents/agent.py`, and the filed results in `evaluations/`.

## What changed

- A frozen corpus of 22 fake servers, 167 tools, 22 skills, 222 tasks and 196 lookups, with padded versions at 1,000 and 10,000 tools.
- Fake MCP servers that log every call, a retrieval harness, and a whole-task runner that scores each task from the servers' call log.
- An Ollama provider for the eval agent, with the prompt batch size tuned for models larger than the GPU.
- Token refresh with the client credentials grant, a quick 45-task check (`--every 5`), a paired comparison tool (`compare_runs.py`), and one command that runs and files a baseline (`run_baseline.py`).
- Scale runs from the same command (`--corpus`), with the filler servers removed afterwards and the token refreshed while they load.
- A model warm-up with retries before the tasks, and the stack's image ids recorded in every run note.
- `evaluations/` with every run's report and how it was produced, and `eval_docs/` with the findings.

## Results

Arm A, today's search, core corpus:

| Test | Result |
|---|---|
| Retrieval top-1: server purpose, skill, tool name, tool capability | 0.85, 0.94, 0.94, 0.33 |
| Collision cases where the right copy of a generic tool is missing | 19 of 40 |
| Whole-task completion, `nemotron-3.5-lightning:30b` | 0.64 (one, two, three tools: 0.84, 0.49, 0.21) |
| Hidden tasks | 0.53 |
| Same on the stack built from upstream `main` | Retrieval identical; completion 0.64 on both builds (interval -0.02 to +0.02) |
| At 1,000 and 10,000 tools | Only tool capability drops (NDCG@10 0.68 to 0.64 and 0.61); the quick check is unchanged at 10,000 |
| Rerun with the same settings | Retrieval identical; about 3% of task outcomes change in each direction, netting to zero |

The eval model was chosen by comparing four local models on the same tasks; `nemotron-3.5-lightning` beat `qwen3:8b` by 0.27 (95% interval 0.21 to 0.33). Full findings: [findings-log.md](findings-log.md).

## How to reproduce

With the local stack up and the local-only overrides applied (below):

```bash
uv run python scripts/brain_eval/run_baseline.py --name tasks-arm-a \
    --skill-base-url https://github.com/<owner>/<repo>/blob/<branch>/tests/fixtures/brain_eval/skills
```

## Security note

Running the eval locally needs `SSRF_ALLOWED_HOSTS=host.docker.internal` in `.env`, so the gateway can reach fake servers on the host. On the older Phase 0 base an auth-server compose override was also needed; upstream compose now passes the setting through, so it is retired. The setting is local-only, gitignored and documented as such; nothing in this change sets it. See [local-setup-notes.md](local-setup-notes.md#security-overrides).

## Tests

- The 189 unit tests for the eval tooling and the eval agent's Ollama settings pass.
- On the merged code, the full suite gives 12,864 passed in a Python 3.14 Linux container; 3 more fail only when the developer's `.env` sets `AUTH_SERVER_URL` ([finding 18](findings-log.md#18-the-merged-code-passes-the-full-suite-on-linux)). Upstream's test setup does not load on Windows ([finding 17](findings-log.md#17-upstreams-test-setup-cannot-load-on-windows)).

## Known limitations and open items

- The scale corpora pad with off-topic servers, so they test noise and generic name collisions, not same-domain near-duplicates ([finding 24](findings-log.md#24-scale-barely-hurts-todays-search-on-this-corpus)).
- Search latency at 10,000 tools is not yet reported separately from loading time.
- Why reruns change about 3% of outcomes is not pinned down ([finding 22](findings-log.md#22-the-eval-reproduces-outcomes-not-paths)); the noise level is measured and documented.
- Wrong destructive tool calls are counted by hand, not reported as a metric ([finding 12](findings-log.md#12-the-agent-sometimes-calls-a-destructive-tool-nobody-asked-for)).
- The Claude confirmation pass is deferred.

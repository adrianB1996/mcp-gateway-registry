# Merge request summary (draft)

Kept current as the work goes on; the final merge request description is written from this. Updated 2026-11-29, end of Phase 0.

## Title

Knowledge-graph search: Phase 0 eval tooling and baselines

## Summary

Builds the evaluation that every later phase of the knowledge-graph search plan is measured with, and records today's search as the baseline (arm A). Nothing in the registry's runtime changes; the work is in `scripts/brain_eval/`, the eval agent in `agents/agent.py`, and the filed results in `evaluations/`.

## What changed

- A frozen corpus of 22 fake servers, 167 tools, 22 skills, 222 tasks and 196 lookups, with padded versions at 1,000 and 10,000 tools.
- Fake MCP servers that log every call, a retrieval harness, and a whole-task runner that scores each task from the servers' call log.
- An Ollama provider for the eval agent, with the prompt batch size tuned for models larger than the GPU.
- Token refresh with the client credentials grant, a quick 45-task check (`--every 5`), a paired comparison tool (`compare_runs.py`), and one command that runs and files a baseline (`run_baseline.py`).
- `evaluations/` with every run's report and how it was produced, and `eval_docs/` with the findings.

## Results

Arm A, today's search, core corpus:

| Test | Result |
|---|---|
| Retrieval top-1: server purpose, skill, tool name, tool capability | 0.85, 0.94, 0.94, 0.33 |
| Collision cases where the right copy of a generic tool is missing | 19 of 40 |
| Whole-task completion, `nemotron-3.5-lightning:30b` | 0.64 (one, two, three tools: 0.84, 0.49, 0.21) |
| Hidden tasks | 0.53 |
| Rerun with the same settings | Identical, lookup for lookup and task for task |

The eval model was chosen by comparing four local models on the same tasks; `nemotron-3.5-lightning` beat `qwen3:8b` by 0.27 (95% interval 0.21 to 0.33). Full findings: [findings-log.md](findings-log.md).

## How to reproduce

With the local stack up and the local-only overrides applied (below):

```bash
uv run python scripts/brain_eval/run_baseline.py --name tasks-arm-a \
    --skill-base-url https://github.com/<owner>/<repo>/blob/<branch>/tests/fixtures/brain_eval/skills
```

## Security note

Running the eval locally needs `SSRF_ALLOWED_HOSTS=host.docker.internal`, and on this branch an auth-server override, so the gateway can reach fake servers on the host. Both are local-only, gitignored and documented as such; nothing in this change sets them. See [local-setup-notes.md](local-setup-notes.md#security-overrides).

## Tests

- The 209 unit tests for the eval tooling and the eval agent pass.
- The full suite passes on Linux (10,846 tests in a Python 3.14 container); one test needs `curl` in the image. On Windows about 100 tests fail for platform reasons unrelated to this change.

## Known limitations and open items

- Scale runs at 1,000 and 10,000 tools are built but not yet run; they will run on the Phase 1 base.
- The registry image digest is not yet recorded in run notes ([finding 14](findings-log.md#14-the-prebuilt-image-tag-moves-and-its-digest-was-not-recorded)).
- Wrong destructive tool calls are counted by hand, not reported as a metric ([finding 12](findings-log.md#12-the-agent-sometimes-calls-a-destructive-tool-nobody-asked-for)).
- The Claude confirmation pass is deferred.

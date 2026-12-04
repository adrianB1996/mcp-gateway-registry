# 2026-12-04-attribution-check

## What and why

Phase 2 remembers a search's goal together with the tools used for it, but nothing in a tool call names the search that led to it. The design gives each call to the caller's most recent search. Half the multi-step tuning tasks search once per step ("close the books", then "trial balance", then "lock period"), so under that rule the search that states the goal keeps only the first step's tool. This check scores candidate rules on a real run before any registry code is written.

It reads the MCP audit records of [docs-text-arm-b](../2026-12-04-docs-text-arm-b/run.md), 1,628 tool calls by the eval's caller between 07:44 and 10:17. Tasks ran one at a time in report order, so each record can be labelled with the task it came from: the 565 searches and 84 skill loads match the report exactly, and 43 of the report's 989 invocations have no audit record (calls the gateway refused or never received). Then each rule gives calls to searches, and the check measures, on each task's first search:

- **recall**: the share of the task's distinct tools that the search was given;
- **leakage**: the share of the tools it was given that belong to another task;
- **complete**: tasks whose first search was given every tool the task called;
- **call leakage**: over every search, the share of attributed calls from another task.

The rules, in `scripts/brain_eval/attribution.py`:

| Rule | A search keeps |
|---|---|
| `next_search` | the calls up to the caller's next search (the design's rule) |
| `chain Gs xN idle Is` | its own calls and those of the searches that follow it, while each later search comes within G seconds of the last event, up to N searches, ending at any gap longer than I seconds |
| `window Ws` | every call within W seconds |

The eval starts each task seconds after the last, while real users pause between tasks, and the chain rule depends on that pause. The check therefore also shifts each task's events by a pause of 30 or 45 seconds, which is what a harness pause between tasks would do.

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase2-personal-memory` at `1151fbb1`, with `attribution.py`, `attribution_check.py` and their tests uncommitted |
| Timeline | `audit_events_default` on the local MongoDB, caller `service-account-admin-bot`, 2026-12-04 07:44:00 to 10:17:30 |
| Files | `attribution.json`: every rule, pause and slice |

```bash
export MONGODB_CONNECTION_STRING='mongodb://<user>:<password>@localhost:27017/?directConnection=true'
uv run python scripts/brain_eval/attribution_check.py evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json --since 2026-12-04T07:44:00 --until 2026-12-04T10:17:30 --output attribution.json
```

## Results

Tuning split (98 tasks with a search and a call; 33 multi-step), first search of each task:

| Rule | Pause | Recall | Multi-step recall | Leakage | Complete | Call leakage |
|---|---|---|---|---|---|---|
| `next_search` | any | 0.737 | 0.603 | 0.008 | 65 | 0.082 |
| `chain 15s x5` | none | 0.968 | 0.906 | 0.342 | 94 | 0.632 |
| `chain 15s x5` | 30 s | 0.968 | 0.906 | 0.031 | 94 | 0.162 |
| `chain 15s x5 idle 30s` | none | 0.963 | 0.891 | 0.342 | 93 | 0.631 |
| `chain 15s x5 idle 30s` | 30 s | 0.953 | 0.891 | 0.000 | 92 | 0.000 |
| `window 60s` | 30 s | 0.987 | 0.961 | 0.083 | 95 | 0.201 |

The hidden split gives the same picture: `next_search` 0.715 recall (0.659 multi-step), `chain 15s x5 idle 30s` with a 30-second pause 0.973 (0.966) with no leakage.

- Without a pause, every rule that reaches past the next search leaks a third of its tools into the next task, because the eval's gap between tasks (median 9.1 s before a task's first search) overlaps the gap before a step's search (median 4.7 s).
- With a pause, the chain alone still leaks when the next task starts with calls instead of a search; the idle limit stops that. An idle limit of 45 s leaks again with a 30-second pause, so the pause must exceed the idle limit.
- `next_search` loses a quarter of the tools of every task and 40% on multi-step tasks, the goals Phase 2 is for.

Finding: [39](../../../../eval_docs/knowledge-graph-search/findings-log.md#39-the-designs-call-attribution-loses-multi-step-goals-a-chain-rule-keeps-them).

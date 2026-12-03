# 2026-11-30-agent-view-replay

## What and why

Arm B lifted tool capability retrieval from top-1 0.33 to 0.85, yet whole-task completion did not move ([arm-b-tasks](../2026-11-29-arm-b-tasks/run.md)). This analysis asks whether the right tools reached the agent at all.

It replays every search query the agent issued in [arm-a-phase1-base](../2026-11-29-arm-a-phase1-base/run.md) and [arm-b-tasks](../2026-11-29-arm-b-tasks/run.md) (406 distinct queries over 222 tasks) against the registry twice, on the same image: once with `SEARCH_TOOL_DOCUMENTS_ENABLED=false` (arm A's search) and once with it on (arm B). For each query it rebuilds what the agent sees the way `agents/agent.py` `search_registry_tools` does: `tools[]` plus every server's `matching_tools`, sorted by `relevance_score`, top 10. A task counts as "shown" when every expected tool appeared in the agent's view for at least one of that task's queries.

## Setup

| | |
|---|---|
| Date | 2026-11-30 |
| Code | `feat/brain-phase1-improved-search` at `9a69fd13`, with the Phase 1a change uncommitted |
| Corpus | core, SHA-256 `558f349fc283...` |
| Image, registry | `brain-eval-registry`, the Phase 1a build; the setting switched through `extra_env/registry.env` |
| Queries | `searches` from both task reports; `max_results` 10, entity types `mcp_server` and `tool`, as the agent asks |
| Files | `view-tool-documents-off.json`, `view-tool-documents-on.json`: per task, the expected tools found in the agent's view and in `tools[]` alone, for each arm's queries |

The replay script was a one-off in a scratch directory. It is worth adding to `scripts/brain_eval/` so this check runs with every arm.

## Results

What the agent saw, per expected tool and per task:

| Queries | Search | Expected tools shown | Tasks with every tool shown | `tools[]` alone, tasks |
|---|---|---|---|---|
| Arm A's | Tool documents off | 0.78 | 0.76 | 0.68 |
| Arm A's | Tool documents on | 0.82 | 0.81 | 0.73 |
| Arm B's | Tool documents off | 0.74 | 0.71 | 0.64 |
| Arm B's | Tool documents on | 0.79 | 0.77 | 0.71 |

Each run against what its own agent saw:

| | Arm A | Arm B |
|---|---|---|
| Every expected tool shown, completed | 140 (63%) | 142 (64%) |
| Every expected tool shown, failed | 28 (13%) | 29 (13%) |
| Some expected tool never shown, failed | 52 (23%) | 49 (22%) |
| Some expected tool never shown, completed | 2 (1%) | 2 (1%) |
| Hidden tasks with every tool shown | 0.69 | 0.73 |
| Tasks with every tool shown, by expected tools (1, 2, 3) | 0.89, 0.77, 0.31 | 0.89, 0.82, 0.31 |

Of arm B's 49 tasks that failed with a tool never shown, 27 are three-tool tasks, 27 had at least one expected tool shown, and 34 made one search or none. Typical cases: "Close the books for October" searched once and never saw `ledgerline/trial_balance`; "Make an offer to Sam Okafor" never saw `talentdesk/get_candidate`; "Move it to the right account" never saw `ledgerline/list_journal_entries`.

Findings: [26](../../../../eval_docs/knowledge-graph-search/findings-log.md#26-the-retrieval-gain-does-not-reach-the-agent) and [27](../../../../eval_docs/knowledge-graph-search/findings-log.md#27-the-eval-agent-never-searches-skills).

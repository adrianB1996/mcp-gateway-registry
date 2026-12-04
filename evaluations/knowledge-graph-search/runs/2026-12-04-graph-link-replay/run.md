# 2026-12-04-graph-link-replay

## What and why

Would a knowledge graph built from metadata show agents the tools they miss, and how does it compare with one built from use, Phase 2's plan? This replay answers that without agent runs. It takes every search query the agent made in [docs-text-arm-b](../2026-12-04-docs-text-arm-b/run.md) (529 distinct queries over 284 tasks) and sends each to the registry in arm B's state. It records what the gateway's `search_registry` shows for it: `tools[]` plus every server's `matching_tools`, ranked by relevance, top 10. It then widens each view with the tools linked to what was shown, for each kind of link, and counts the tasks where every expected tool appears in at least one of the task's views.

The link kinds, all in `scripts/brain_eval/graph_links.py`:

| Links | Built from | Available to a real registry? |
|---|---|---|
| `server` | tools on the same server | yes |
| `params` | a shared input parameter name, ignoring names more than 10 tools share | yes |
| `words` | shared uncommon words in tool names and descriptions | yes |
| `entities` | shared business entities that `nemotron-3.5-lightning:30b` extracted from each tool's metadata, the usual way a knowledge graph is built from text | yes, with a local model |
| `skills` | tools a skill declares together | rarely: real skills seldom set `allowed_tools`, and the registry is not sent the corpus's lists, which were written with the goals |
| `use` | tools invoked in the same goal's tuning runs that ended without hitting a limit | after use; a stand-in for Phase 2's memory with perfect goal matching, so an upper bound |

Each kind adds at most 3, 5 or 10 tools per query. A seed's links count more the higher it ranked.

It measures what search could show; whether an agent would use the extra tools needs an agent run. A tool in view is not always called: in docs-text-arm-b, every expected tool was shown and the task still failed in 43 tasks.

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase1-improved-search` at `df016c74`, with `graph_links.py`, `replay_views.py` and their tests uncommitted |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Registry | `brain-eval-registry, id sha256:5f431b14966c`, arm B (tool documents on), the two scan-disabled servers enabled as in docs-text-arm-b |
| Queries | `searches` from docs-text-arm-b's `tasks.json`; `max_results` 10, no entity type filter, as the gateway sends |
| Entity model | `nemotron-3.5-lightning:30b` on Ollama 0.40.19, temperature 0, seed 0, JSON output, 187 tools in 5.4 minutes |
| Files | `views.json` (each task's queries and ranked views), `entities.json` (prompt and entities per tool), `scores.json` (every link kind, limit and slice) |

```bash
uv run python scripts/brain_eval/replay_views.py views evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json --output views.json
uv run python scripts/brain_eval/replay_views.py entities --output entities.json
uv run python scripts/brain_eval/replay_views.py score evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json --views views.json --entities entities.json --output scores.json
```

## Results

Tasks with every expected tool shown, at 5 added tools per query. "Rescued" counts tasks that had a tool missing and now show all; "useful" is the share of added tools that were an expected tool; "writes" is added tools that change something, per query.

| Links | All hidden (176) | Seen goal, multi-step (56) | Unseen goal (84) | Three-tool tasks (49) | Added per query, hidden | Useful, hidden | Writes per query, hidden |
|---|---|---|---|---|---|---|---|
| None (arm B as run) | 0.778 | 0.750 | 0.738 | 0.327 | 0 | | 0 |
| `server` | 0.801 | 0.768 | 0.774 | 0.408 | 4.7 | 0.3% | 0.60 |
| `params` | 0.858 | 0.786 | 0.869 | 0.531 | 4.3 | 1.2% | 1.25 |
| `words` | 0.835 | 0.768 | 0.833 | 0.490 | 5.0 | 0.7% | 0.80 |
| `entities` | 0.807 | 0.768 | 0.786 | 0.429 | 5.0 | 0.5% | 0.66 |
| `skills`, best case | 0.875 | 0.768 | 0.929 | 0.633 | 2.8 | 2.2% | 1.00 |
| `use`, upper bound | 0.807 | 0.839 | 0.738 | 0.429 | 0.3 | 8.5% | 0.03 |

On the hidden split, the tasks rescued out of 39 with a tool missing: `params` 14, `words` 10, `entities` 5, `server` 4, `skills` 17, `use` 5. On the 56 seen multi-step tasks, out of 14: `use` 5, every metadata kind 1 or 2. On the 84 unseen-goal tasks, out of 22: `skills` 16, `params` 11, `words` 8, `use` 0 by construction. On the tuning split, where 82% of tasks already show every tool, the metadata kinds land closer together, 0.84 to 0.87 against 0.824, with `words` ahead. At 10 added tools `words` catches up with `params`; at 3, every kind gains less. The full tables are in `scores.json`.

Shown against completed in docs-text-arm-b: 183 tasks shown and completed, 43 shown and failed, 56 not shown and failed, 2 not shown and completed. On the 56 seen multi-step tasks: 29, 13, 14 and 0. Twelve tasks made no search at all; no link can help them.

Finding: [38](../../../../eval_docs/knowledge-graph-search/findings-log.md#38-a-metadata-graph-helps-new-goals-a-use-graph-helps-repeated-ones).

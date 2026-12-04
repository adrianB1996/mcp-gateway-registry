# 2026-12-04-combined-graph-replay

## What and why

The brain as built (arm C) holds one kind of link: a caller's past search led to these tools. The plan's knowledge graph links tools, skills and servers to each other. The graph-link replay ([finding 38](../../../../eval_docs/knowledge-graph-search/findings-log.md#38-a-metadata-graph-helps-new-goals-a-use-graph-helps-repeated-ones)) scored each kind of link alone; this replay merges them, caps the tools added per search, and compares the mix with the brain as built, before anything is built in the registry.

It reuses docs-text-arm-b's searches and what search showed for each ([graph-link-replay](../2026-12-04-graph-link-replay/run.md) `views.json`), and the query vectors of [memory-replay](../2026-12-04-memory-replay/run.md). The link kinds, all in `scripts/brain_eval/graph_links.py` and `combined_graph.py`:

| Kind | Built from | Learns from use |
|---|---|---|
| `server` | tools on the same server | no |
| `params` | a shared, uncommon input parameter name | no |
| `words` | shared uncommon words in tool names and descriptions | no |
| `follows` | tools one search's chain led to, linked to each other (the registry's chain rule on the run's audit timeline, with a 35 s pause between tasks) | yes |
| `memory` | the brain as built: `worked_before` on query vectors, at 0.5 and 1 | yes |
| `skills` | tools a skill declares together; best case, since the corpus declares them for every skill and real skills seldom do | no |

Each kind's scores for a search are divided by that kind's best, summed with the mix's weights, and the top 3, 5 or 8 tools not already shown are added. The mixes and caps were fixed before scoring. `follows` and `memory` learn from the tuning half only; a tuning task is scored with neither seeing its own chains, so the tuning split is a fair place to choose a mix.

As in finding 38, this measures what search could show. Whether the agent uses extra tools, or is distracted by them, needs an agent run.

## Setup

| | |
|---|---|
| Date | 2026-12-04 |
| Code | `feat/brain-phase2-personal-memory` at `ded72d8d`, with `combined_graph.py`, the `graph_links.py` additions and their tests uncommitted |
| Corpus | core, SHA-256 `36f691ff3df1...` |
| Inputs | docs-text-arm-b `tasks.json`; its audit records between 07:44:00 and 10:17:30 UTC (1,628 calls; 43 reported calls not in the timeline, as in finding 39); graph-link-replay `views.json`; memory-replay `texts.json` and `vectors.json` |
| Files | `chains.json` (every search's query and the tools of its chain), `scores.json` (every mix, cap and slice) |

```bash
uv run python scripts/brain_eval/combined_graph.py chains evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json --since 2026-12-04T07:44:00 --until 2026-12-04T10:17:30 --output chains.json
uv run python scripts/brain_eval/combined_graph.py score evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json --views ../2026-12-04-graph-link-replay/views.json --chains chains.json --texts ../2026-12-04-memory-replay/texts.json --vectors ../2026-12-04-memory-replay/vectors.json --output scores.json
```

## Results

Tasks that had an expected tool missing from every view and now show all of them ("rescued"), with what the additions cost. "Useful" is the share of added tools that were an expected tool; "writes" is added tools that change something, per search.

| Mix, cap | Tuning, of 19 | Hidden, of 39 | Seen goal multi-step, of 14 | Unseen goal, of 22 | Added per search | Useful, hidden | Writes per search |
|---|---|---|---|---|---|---|---|
| `memory` (as built) | 2 | 5 | 3 | 2 | 0.3 | 10.7% | 0.06 |
| `follows`, 5 | 4 | 8 | 5 | 3 | 4.2 | 1.1% | 0.54 |
| `params`, 5 | 4 | 14 | 2 | 11 | 4.3 | 1.2% | 1.25 |
| all realistic, 5 | 6 | 15 | 4 | 10 | 5.0 | 1.3% | 0.92 |
| all realistic, use x2, 3 | 6 | 12 | 4 | 7 | 3.0 | 1.8% | 0.53 |
| all realistic, use x2, 5 | 6 | 15 | 5 | 9 | 5.0 | 1.3% | 0.92 |
| all realistic, use x2, 8 | 7 | 18 | 6 | 11 | 8.0 | 1.0% | 1.39 |
| `skills`, best case, 5 | 3 | 17 | 1 | 16 | 2.8 | 2.2% | 1.00 |
| all realistic + `skills`, 5 | 5 | 19 | 5 | 13 | 5.0 | 1.5% | 1.03 |

"All realistic" is `memory`, `follows`, `params`, `words` and `server` at weight 1; "use x2" doubles `memory` and `follows`. On three-tool hidden tasks, every expected tool is shown on 0.327 of 49 as run, 0.429 with `memory`, 0.551 with all realistic use x2 at 3, and 0.592 at 5.

- On the tuning split, all realistic with use x2 at a cap of 3 rescues as many tasks as any mix at 3 or 5 (6 of 19) with the fewest additions, so it is the mix this replay chooses. On the hidden split it rescues 12 of 39 against memory's 5: 4 of 14 on the seen multi-step slice (memory 3) and 7 of 22 on unseen goals (memory 2).
- The graph's gain over memory is mostly on goals nobody pursued before, through `params`. On the seen multi-step slice it adds one or two tasks over memory alone.
- The price is noise. Memory adds 0.3 tools per search, a tenth of them needed; the mix adds 3, under 2% of them needed, and half a write tool per search. Memory stays the precise part of any mix.
- `follows` alone, the use graph keyed on tools instead of query text, rescues 5 of 14 on the seen multi-step slice at a cap of 5, more than memory's 3, but at 4 tools per search.

Finding: [41](../../../../eval_docs/knowledge-graph-search/findings-log.md#41-a-combined-graph-would-show-every-tool-on-two-to-three-times-as-many-tasks-as-memory-at-ten-times-the-added-tools).

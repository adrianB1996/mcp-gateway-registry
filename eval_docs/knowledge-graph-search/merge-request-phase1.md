# Merge request draft: Phase 1a, per-tool search documents

Kept current as the work goes on; the final merge request description is written from this. Updated 2026-12-04.

## Branch

`feat/brain-phase1-improved-search`, branched from `feat/brain-eval`, which it depends on for the eval tooling and the arm A baselines ([merge-request-summary.md](merge-request-summary.md)).

## Title

Search: index each MCP tool as its own document, embedded with its server's context

## Summary

A server's search entry has one vector built from all of its tools, so a tool can only be found through its server, and the tools inside a server hit are ranked by keyword overlap alone. A request phrased the way a user would say it shares few words with a tool's name, and a generic tool such as `search` cannot outrank its copies on other servers.

This change gives every model-visible tool its own search document, embedded from the tool's name, description and parameter names followed by its server's name, description and tags, and ranks tools by their own vector and keyword score. Server, agent and skill results are unchanged.

## What changed

- `registry/repositories/documentdb/tool_search.py` (new): builds tool documents, scores them on keywords and shapes them as results, the same shape as tools lifted from a server hit, so the search route treats both alike.
- `registry/repositories/documentdb/search_repository.py`:
  - Tool documents live in their own collection, `mcp_tool_embeddings_<dimensions>`. On DocumentDB a vector search picks its `k` nearest documents before any filter; mixed into the main collection, ten times as many tool documents would crowd servers, agents and skills out of those `k`.
  - `index_server()` writes a server's tool documents each time, copying its enabled flag and status, re-embedding only tools whose text changed (one batch call per server) and deleting tools it no longer has. Failures are logged, never raised; search falls back to the old behaviour while documents are missing.
  - `remove_entity()` deletes a server's tool documents and fails if it cannot, so a deleted server's tools cannot stay searchable.
  - A search that asks for tools (`entity_types` includes `tool`, or is unset) ranks tool documents with the configured fusion and returns the best `_tool_extraction_limit(max_results)`, the same budget as before. On DocumentDB, keyword overlap re-ranks the vector candidates instead of adding a capped, unsorted keyword set. A request for `tool` alone now returns tools instead of nothing.
  - `initialize()` creates the tool collection's vector and `server_path` indexes.
- `registry/core/config.py`: `SEARCH_TOOL_DOCUMENTS_ENABLED`, default `true`. Off restores the previous behaviour exactly.
- Documented in `.env.example`, `docs/unified-parameter-reference.md` and `docs/design/hybrid-search-architecture.md`.

## Results

Arm B against arm A on the same build, local stack, `nemotron-3.5-lightning:30b` for whole tasks ([findings 25 to 37](findings-log.md#25-per-tool-documents-fix-the-retrieval-gap-at-every-scale)):

| Test | Before | After |
|---|---|---|
| Tool capability top-1, core corpus | 0.33 | 0.85 (NDCG@10 +0.21, interval +0.12 to +0.30) |
| Same at 1,000 and 10,000 tools | 0.33, 0.33 | 0.85, 0.76 (NDCG@10 +0.26 and +0.23) |
| Collision cases where the right server's copy is missing | 20 of 40 | 2 of 40 (3 at 10,000 tools) |
| Real vendors' overlapping documentation tools, top-1 | 0.40 | 0.80 (NDCG@10 +0.23, interval +0.12 to +0.35) |
| Server purpose, skill, tool name lookups | 0.85, 0.94, 0.94 | unchanged, unchanged, +0.004 NDCG@10 |
| Whole-task completion, 222 tasks | 0.640 | 0.649 (interval -0.04 to +0.06): no measurable change |
| Same, generic gateway client | 0.644 | 0.662 (interval -0.03 to +0.07): no measurable change |
| Clean completion, generic gateway client | 0.626 | 0.644 (interval -0.03 to +0.07) |
| Completion, extended corpus of 284 tasks, generic gateway client | 0.630 | 0.662 (interval -0.004 to +0.067) |
| Index time, 10,000-tool corpus | | about two minutes more, for the tool embeddings |

### What the results mean

- **Search got much better at finding tools.** A tool described in a user's own words comes first 85% of the time instead of 33%, and the right server's copy of a generic tool is almost never missing. Nothing else got worse, and the cost is about two minutes of extra indexing at 10,000 tools.
- **Agents did not finish more tasks.** Two different eval agents, one with a task-focused prompt and one that sees only what Claude, ChatGPT or Copilot would see through the gateway, both show a gain within noise, and so does a third pair of runs on a corpus extended with six real documentation servers. All three lean the same way, so a small gain of a few hundredths is likely; a second arm B run on the extended corpus completed 0.651, so that pair's difference is +0.02 to +0.03 depending on the run ([finding 37](findings-log.md#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)). Any gain sits in single-tool tasks; three-tool tasks complete 28% of the time on both arms ([finding 32](findings-log.md#32-with-realistic-data-the-gateway-client-runs-are-the-baseline-and-phase-1a-still-does-not-move-completion)).
- **Why:** the agent's own queries were already close to tool names, so today's search found most tools it asked for. Its misses are steps the request never names, such as the trial balance in "close the books", and no search can return a result for a query nobody makes ([finding 26](findings-log.md#26-the-retrieval-gain-does-not-reach-the-agent)).
- **So the change is offered for its retrieval gain.** It removes a real failure, the wrong server's copy of a tool, which matters more as servers overlap, and it shows that the remaining gap is knowing which tools a goal involves. That is what Phase 2's memory is for.

## How to reproduce

```bash
uv run python scripts/brain_eval/run_baseline.py --name arm-b --arm B \
    --skill-base-url https://github.com/<owner>/<repo>/blob/<branch>/tests/fixtures/brain_eval/skills \
    --compare-retrieval evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/retrieval.json \
    --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/tasks.json
```

## Tests

- New: `tests/unit/repositories/test_tool_search_documents.py` (document building, keyword scoring, ranking, sync, fallback, the DocumentDB tool path).
- Updated where behaviour changed on purpose: a `tool`-only search, and `remove_entity()` deleting tool documents.
- The full suite passes in a Python 3.14 Linux container (12,873 passed; 11 MongoDB integration tests pass with the stack's `.env`; one test needs `curl`, which the image lacks).

## Known limitations and open items

- Measured on MongoDB Community Edition, which takes the client-side search path. The DocumentDB path is unit-tested only; one run against a real DocumentDB is due before this goes upstream ([finding 28](findings-log.md#28-the-documentdb-search-path-is-unit-tested-not-measured)).
- On MongoDB CE every search ranks every tool document in Python; fine at 10,000 tools in these runs, but it grows with the catalog.
- Skill bodies in the skill index (Phase 1b) are not part of this change.

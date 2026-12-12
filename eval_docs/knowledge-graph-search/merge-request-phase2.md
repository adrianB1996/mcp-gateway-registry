# Merge request draft: Phase 2, personal memory for search

Kept current as the work goes on; the final merge request description is written from this. Updated 2026-12-10.

## Branch

`feat/brain-phase2-personal-memory`, branched from `feat/brain-phase1-improved-search`, which it depends on for per-tool search documents and the eval tooling ([merge-request-phase1.md](merge-request-phase1.md)).

## Status

Not proposed for merge as a feature. The eval did not clear Phase 2's bar ([finding 42](findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar)). The code is off by default and changes nothing with `BRAIN_ENABLED=false`, so it can stay on the branch as the base for a graph core, or be offered as an experimental, off-by-default option. Which of those happens is open. Since then, on long flows across servers that the first test lacked, memory cleared the bar on repeated goals: round 3 completion 0.17 to 0.43 (+0.259, interval +0.074 to +0.444), with a third fewer tool calls ([finding 54](findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third)). At 5,000 tools with look-alike copies it held: completion 0.161 to 0.283 on the long-flow tasks (+0.122, interval +0.044 to +0.211), level in round 1 and ahead once memory has learned, while on short tasks it still does nothing. The recommendation in [finding 66](findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little) is to offer it as an opt-in, off by default, for deployments where agents repeat multi-step workflows across servers.

## Title

Search: remember which tools a caller used after a search, behind `BRAIN_ENABLED`

## Summary

Agents miss the steps of a goal that the request never names, such as the trial balance in "close the books" ([finding 26](findings-log.md#26-the-retrieval-gain-does-not-reach-the-agent)). Better ranking cannot fix that, because nobody searches for the missing step. This change lets the registry remember, per caller, which tools followed a search, and return them as `worked_before` the next time the same caller searches for something similar. Search results themselves never change.

## What changed

- `registry/brain/` (new): each search records the query's vector for the caller (`repository.py`). A learning pass (`learning.py`) matches the caller's audited tool calls to their searches with the chain rule from [finding 39](findings-log.md#39-the-designs-call-attribution-loses-multi-step-goals-a-chain-rule-keeps-them), and `memory.py` returns tools that followed similar past searches, filtered by the caller's current access (`access.py`).
- `registry/api/search_routes.py`: with the brain on, a search response gains `search_id` and `worked_before`; with it off, the response is unchanged.
- `registry/api/brain_routes.py`: `POST /api/brain/learn` (admin) runs a learning pass; `DELETE /api/brain/searches` clears the caller's own history.
- `servers/mcpgw/server.py`: `search_registry` passes `search_id` and `worked_before` through to clients.
- `registry/core/config.py`: `BRAIN_ENABLED` (default `false`), `BRAIN_MIN_SCORE` (0.5) and `BRAIN_INFERRED_MIN_OBS` (1), chosen on the tuning split ([finding 40](findings-log.md#40-agents-queries-for-one-goal-match-weakly-memory-adds-little-visibility)), plus the chain rule and learning interval settings.
- Search takes an optional `use_case`, one sentence on what the user is trying to get done; `search_registry` asks the agent to set it unless the user named a specific tool. With one, memory matches the caller's past use cases by meaning and words (`BRAIN_USE_CASE_MIN_SCORE`, 0.3), storing the use case's vector and hashed words, never its text. Offline it recalled more of the needed tools ([finding 49](findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing)). Live, asking for it lifted completion from 0.66 to 0.73 with the brain off (+0.073, interval +0.026 to +0.122, against one run without it), while memory matched on it added +0.020 more (interval -0.015 to +0.056), short of the bar ([finding 51](findings-log.md#51-asking-the-agent-for-a-use-case-lifts-completion-by-itself-memory-on-it-adds-little-more)).
- `BRAIN_MAX_FLOWS` (default 0, experimental): above 0, `worked_before` holds up to that many entries, each one earlier task's tools in the order called (`memory.worked_before_flows`). On its own it did not help on long flows (round 3 0.37 against 0.43 pooled, inside the noise); with a description sentence asking the agent not to stop before the last step it reached 0.59 but raised unrequested writes from 0.12 to 0.19 per task, so the sentence is not shipped ([finding 57](findings-log.md#57-memory-as-ordered-flows-lifts-round-3-further-but-adds-unrequested-writes), [finding 58](findings-log.md#58-ordering-alone-adds-nothing-the-gain-in-finding-57-came-with-the-instruction)).
- `servers/mcpgw/server.py`: the `worked_before` paragraph of `search_registry`'s description asks the agent, for the same kind of task, to check each listed tool against the user's request, use the ones it needs, and not stop before the last step it asks for. On long flows this lifted round 3 with pooled memory from 0.43 to 0.61 (+0.185, +0.018 to +0.352), against 0.28 for the brain off with the same description, at the same unrequested writes per task as brain off ([finding 59](findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off)).
- Shared use cases (Phase 3, experimental, `BRAIN_SHARED_ENABLED`, default `false`): `registry/brain/shared.py` joins callers' successful searches with a use case into use cases shared across callers, offered to others under `"scope": "shared"` once `BRAIN_SHARED_MIN_USERS` (3) distinct callers used the use case and each tool. Admin routes `POST /api/brain/share`, `GET` and `DELETE /api/brain/use-cases`. On the enterprise test pack: +0.074 (0 to +0.167) overall against brain off, inside the noise, with one goal clearly helped; one attacker could not plant a tool, three could, and the agent declined to call it ([finding 60](findings-log.md#60-shared-use-cases-help-the-one-goal-they-fully-cover-and-hold-against-one-attacker-not-three)). Join defaults retuned there (0.45, 0.2).
- Skill step tools (experimental, `BRAIN_SKILL_LINKS_ENABLED`, default `false`): `registry/brain/skills.py`. Reading a SKILL.md through `GET /api/skills/{name}/content` (and `get_skill_content`) also returns `step_tools`: each step of the skill with a tool found by the registry's search, and with the brain on, the tools this caller and others used after reading it (learned from the audit log's skill reads). `worked_before` entries can name the skill whose steps cover them. Links are cached by content hash in `brain_skill_links`; learned reads are in `brain_skill_reads`, deleted with the caller's history. Live on the enterprise corpus it cut missed tools on tasks that read a skill by about 0.8 per task but did not change completion (B+links -0.038, C+links +0.030 against their arms, both within one or two goals), since agents read a skill on one task in eight; search linked several steps of a skill to one tool ([finding 64](findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool)).
- Storage uses only operations MongoDB CE and DocumentDB 5.0 share.
- Documented in `docs/brain.md`, `.env.example` and `docs/unified-parameter-reference.md`.

## Results

Arm C (Phase 1a plus memory) against arm B (Phase 1a), three runs each on the extended corpus, generic gateway client, `nemotron-3.5-lightning:30b`, each task's score being its mean over its arm's runs ([finding 42](findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar)):

| Hidden slice | Tasks | Arm B | Arm C | Change (95% interval) |
|---|---|---|---|---|
| Seen goal, multi-step: the test | 56 | 0.554 | 0.583 | +0.030 (-0.030 to +0.095) |
| Seen goal, one step | 36 | 0.787 | 0.750 | -0.037 (-0.102 to +0.009) |
| Unseen goal | 84 | 0.575 | 0.559 | -0.016 (-0.059 to +0.024) |
| All hidden | 176 | 0.612 | 0.606 | -0.006 (-0.036 to +0.026) |
| Three expected tools | 39 | 0.188 | 0.274 | +0.086 (+0.017 to +0.171) |

The bar, set before the runs, was about +0.1 on the 56-task slice with an interval that excludes zero, and no loss elsewhere.

### What the results mean

- **It does not clear the bar.** +0.030 is a third of the target, and the interval includes zero.
- **It works where it should.** Seen-goal tasks that need three tools go from 0.178 to 0.378 (15 tasks, 4 won, none lost); unseen-goal three-tool tasks, where memory has nothing to recall, do not move. That split was made after the results, so it is a lead.
- **It costs a little elsewhere.** Two-tool tasks lose about 0.035, seen goal or not, which cancels most of the gain.
- **Why the gain is small:** agents word one goal differently each time, so few new searches are close enough to a past one to recall it. A replay found memory shows every needed tool on 5 of 39 hidden tasks that lacked one ([finding 41](findings-log.md#41-a-combined-graph-would-show-every-tool-on-two-to-three-times-as-many-tasks-as-memory-at-ten-times-the-added-tools)).

## How to reproduce

```bash
uv run python scripts/brain_eval/run_baseline.py --name brain-arm-c-1 --arm C --memory --skip-load \
    --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
uv run python scripts/brain_eval/run_baseline.py --name brain-arm-b-hidden-3 --arm B --split hidden \
    --skip-load --skip-retrieval
```

The registry needs `BRAIN_ENABLED=true` and `BRAIN_LEARN_INTERVAL_SECONDS=0` for arm C and `BRAIN_ENABLED=false` for arm B; see `scripts/brain_eval/README.md`.

## Tests

- New: `tests/unit/brain/` (hooks, learning, memory, repository, service, shared use cases, skill step tools, routes).
- `tests/unit/brain_eval` and `tests/unit/brain` pass in a Python 3.14 Linux container. The full suite is to be run before this is proposed.

## Known limitations and open items

- Measured on MongoDB CE only; the DocumentDB path is unit-tested ([finding 28](findings-log.md#28-the-documentdb-search-path-is-unit-tested-not-measured)).
- Search latency was not recorded in the Phase 2 runs. The learning-curve runs record it: memory adds 23 ms to the median search (0.225 s against 0.201 s).
- The eval scored completion once, after one pass of learning, and did not record whether agents used `worked_before`; arm C took more steps and calls than arm B at the same speed. A learning-curve test that runs each goal three times and scores steps, wrong calls and time ([finding 43](findings-log.md#43-phase-2s-test-measured-completion-once-and-could-not-see-whether-memory-was-used)), on `gemma4:12b`, which fits the 12 GB GPU ([finding 44](findings-log.md#44-gemma412b-fits-the-12-gb-gpu-and-matches-nemotron-at-half-the-time-per-task)), also missed its bar: memory's lead on repeated goals grew from -0.011 in round 1 to +0.044 in round 3 (interval -0.005 to +0.104), and unneeded calls rose by 0.13 per task. The agent uses what memory adds, but more than half of it is wrong, because memory keeps every tool a caller called after a search ([finding 45](findings-log.md#45-memory-helps-repeated-goals-a-little-by-round-3-but-misses-the-learning-curve-bar)). With perfect outcome feedback, learning only from tasks the scorer marked right, the costs went away but round 3 stayed level with memory without feedback, still short of the bar; the wrong additions that remain come from how memory recalls, not from failed tasks ([finding 46](findings-log.md#46-even-perfect-outcome-feedback-does-not-lift-memory-past-the-bar)).
- `report_outcome`, `previous` and the feedback page from the design are not built.
- Skill step tools: links from search over a clause and the skill's description often give several steps the description's tool; the enterprise test pack's own skills were not registered in the live test ([finding 64](findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool)).
- Scale with look-alike copies: at 5,000 tools, where the registry holds regional, archive and sandbox copies of the same servers, a quarter of task runs call a copy and none of them complete; completion falls by 0.08 to 0.10 in every arm, and memory and skill step tools recover little of it. Phase 1a keeps its search lead over the registry's previous search at that size (NDCG@10 0.886 against 0.805), but both pick copies alike. Search ranking by scope or instance is not built. The registry's security scan switched off most filler servers, so 2,886 tools were visible ([finding 65](findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete)). Memory does not reduce calls to copies on the long-flow tasks either (0.328 of task runs against 0.372, within the noise; [finding 66](findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little)).

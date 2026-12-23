# Personal memory for search (brain)

The brain lets the registry remember, for each caller, which tools they went on to call after a search, and return those tools the next time the same caller searches for something similar. It is Phase 2 of the plan in [design/knowledge-graph-search.md](design/knowledge-graph-search.md), and it is off by default.

Measured over three eval runs, it raised completion on repeated multi-step goals by 0.03, short of the 0.1 its phase required, though it helped most on goals that need three tools ([finding 42](../eval_docs/knowledge-graph-search/findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar)). On long flows across several servers, added to the eval later, it did clear the bar: on repeated goals in the third round, completion rose from 0.17 to 0.43 with a third fewer tool calls ([finding 54](../eval_docs/knowledge-graph-search/findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third)). With the search tool's description asking the agent to check each remembered tool against the request and not stop before the last step, as the gateway's `search_registry` now does, round 3 rose to 0.61 against 0.28 for the brain off with the same description, with the same unrequested writes per task ([finding 59](../eval_docs/knowledge-graph-search/findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off)). It helps only goals the same caller has pursued before. It stays off by default while that result is weighed; leave it off unless you are evaluating it.

## What it adds

With `BRAIN_ENABLED=true`, a search through `POST /api/search/semantic`, and so through the gateway's `search_registry` tool, gains two fields:

```json
{
  "search_id": "srch_5c1e0b...",
  "worked_before": [
    {
      "scope": "you",
      "tools": [
        {"route": "/ledgerline", "tool": "trial_balance"},
        {"route": "/ledgerline", "tool": "lock_period"}
      ],
      "succeeded": 2,
      "failed": 0,
      "last_used": "2026-12-04"
    }
  ]
}
```

- Search results are never reordered, removed or added to. `worked_before` sits beside them.
- `worked_before` holds only the caller's own history, and only tools the caller can still find through search: the server is enabled and visible to them, and the tool is still on it, allowed and not blocked.
- With nothing learned, `worked_before` is empty and the rest of the response is what search returns without the brain.
- With the brain off, the response has neither field.

### The use case

Search takes an optional `use_case`: one sentence on what the user is trying to get done, such as "Refund a customer who was charged twice for order 1182". The gateway's `search_registry` tool asks the agent to set it on every search unless the user named a specific tool, and to keep it the same for every search of one task. It never changes the search results. With the brain on, a search that has one is matched by its use case instead of its query (see step 3 below). A search without one works as before.

The eval found that matching on such a summary, by meaning and words together, recalls more of the tools a task needed than matching on the agent's short queries ([finding 49](../eval_docs/knowledge-graph-search/findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing)). Live, the agent set it on every search, and asking for it lifted completion by about 0.07 with the brain off, more than memory matched on it added with the brain on, +0.02 ([finding 51](../eval_docs/knowledge-graph-search/findings-log.md#51-asking-the-agent-for-a-use-case-lifts-completion-by-itself-memory-on-it-adds-little-more)). So the option is worth keeping in the search tool whether or not the brain is enabled.

## How it learns

1. **Each search is recorded**: the caller's username, the time, and the query's vector from the search index's own embedding model. With a use case, also its vector and its words and ids, each stored as a SHA-256 hash. Neither the query text nor the use case text is stored.
2. **A learning pass matches calls to searches.** It reads the caller's MCP audit records (`audit_events`), which name the caller, the server path, the tool and the time of every authorised tool call through the gateway. Nothing in a call names the search that led to it, so the brain matches by time with a chain rule:
   - a search keeps the tool calls that follow it;
   - it also keeps the calls of later searches made within `BRAIN_CHAIN_GAP_SECONDS` of the caller's previous event, up to `BRAIN_CHAIN_MAX_SEARCHES` searches, so an agent that searches once per step of a task has the whole task remembered under the search that stated the goal;
   - the chain ends at any idle gap longer than `BRAIN_IDLE_SECONDS`, or `BRAIN_REPORT_WINDOW_MINUTES` after the search.
   A search whose chain led to calls is recorded as succeeded; one that led to none, as unused. The rule and its defaults come from the eval's [finding 39](../eval_docs/knowledge-graph-search/findings-log.md#39-the-designs-call-attribution-loses-multi-step-goals-a-chain-rule-keeps-them).
3. **A later search is compared with the caller's learned searches.** Without a use case, past searches whose query vectors have a cosine similarity of at least `BRAIN_MIN_SCORE` count. With one, only past searches that had a use case are compared, by a hybrid score: the mean of the use case vectors' cosine and a TF-IDF cosine over their hashed words, with word weights from the caller's own use cases. Those scoring at least `BRAIN_USE_CASE_MIN_SCORE` count, if they also score at least 70% as high as the closest one that succeeded, so weak matches do not crowd out a close one. Either way, a tool is returned once at least `BRAIN_INFERRED_MIN_OBS` of them led to it, most often used first. With `BRAIN_MAX_FLOWS` above 0, `worked_before` instead holds up to that many entries, each the chain of one matching past search with its tools in the order they were called, the closest first; a chain whose tools a closer entry already holds is skipped. On its own this did not help: on long flows the eval found round 3 completion at 0.37 against 0.43 for pooled entries, inside the noise ([finding 58](../eval_docs/knowledge-graph-search/findings-log.md#58-ordering-alone-adds-nothing-the-gain-in-finding-57-came-with-the-instruction)). The setting is off by default.

Learning runs every `BRAIN_LEARN_INTERVAL_SECONDS`, and on demand through `POST /api/brain/learn` (admin only). Set the interval to `0` to learn only on demand, as the eval does.

## Shared use cases (experimental)

With `BRAIN_SHARED_ENABLED=true` as well, the brain also pools callers' successful searches into use cases shared across callers, Phase 3 of the design. It is off by default. On the eval's enterprise test pack it formed single-goal use cases and helped the one goal whose main steps three colleagues repeated, with overall completion inside the noise (+0.07, 0 to +0.17); one attacker could not plant a tool, three could ([finding 60](../eval_docs/knowledge-graph-search/findings-log.md#60-shared-use-cases-help-the-one-goal-they-fully-cover-and-hold-against-one-attacker-not-three)).

1. **A share pass joins searches into use cases.** It runs after each timed learning pass, and on demand through `POST /api/brain/share` (admin only). It works in batches of `BRAIN_SHARED_BATCH_SIZE` searches, holding the pass lease for one batch at a time, until none wait or it has run for `BRAIN_SHARED_PASS_SECONDS`; its result says whether any are `more_waiting`. It takes each learned, successful search that had a use case and finds the nearest shared use case by the same hybrid score as step 3, with word weights over the shared use cases. The search joins it when the score is at least `BRAIN_SHARED_JOIN_SCORE` and its tools overlap the use case's core tools (those at least half its searches used) by a Jaccard index of at least `BRAIN_SHARED_MIN_OVERLAP`. Otherwise it starts a new use case. On the eval's enterprise pack, searches for different goals scored at most 0.41, look-alikes such as a contractor's and an employee's onboarding included, while agents doing the same goal often used different tools; so the score does most of the separating and the overlap check is light ([finding 60](../eval_docs/knowledge-graph-search/findings-log.md#60-shared-use-cases-help-the-one-goal-they-fully-cover-and-hold-against-one-attacker-not-three)). Joining moves the use case's vector toward the search's, adds its hashed words, and counts each tool's searches, callers and step positions.
2. **A search with a use case also gets matching shared use cases.** Use cases scoring at least `BRAIN_SHARED_MIN_SCORE` are returned under `"scope": "shared"`, after the caller's own entries, up to `BRAIN_SHARED_MAX_ENTRIES`. A use case is shown to others only once at least `BRAIN_SHARED_MIN_USERS` distinct callers joined it, and a tool in it only once that many callers used it, at least a third of its searches used it, and it is no more common across all use cases than inside this one. A use case the caller joined is left out, since their own history covers it. Tools are filtered by the caller's access as for their own entries.

```json
{
  "scope": "shared",
  "use_case_id": "uc_3f9a1c2b7e0d4a51",
  "users": 4,
  "tools": [{"route": "/contractvault", "tool": "create_nda"}, {"route": "/accessgate", "tool": "provision_account"}],
  "succeeded": 4,
  "failed": 0,
  "last_used": "2026-12-10"
}
```

The minimum number of callers is the only control on what reaches other callers: nobody reviews a use case. One account, however often it searches, cannot make a use case or a tool visible to others, but `BRAIN_SHARED_MIN_USERS` accounts acting together can. Raise it with the number of users. The eval's poisoning test measures both cases. Each registry process keeps a copy of the use cases, read again every `BRAIN_SHARED_REFRESH_SECONDS` and after a share pass, holding at most `BRAIN_SHARED_MAX_USE_CASES`.

Not built yet from the design: names, descriptions and the editor, the reporting page, dismissing a suggestion, merging and retiring use cases, and a rising user floor.

**Several registry replicas.** Each replica runs its own timer, but learning and share passes, and every change to shared use cases, run under one lease in the database (`brain_locks_<namespace>`), so one replica at a time does them; another replica's pass in the meantime is skipped and reports `skipped`. Without the lease, two share passes at once wrote duplicate use cases and counted searches twice ([finding 69](../eval_docs/knowledge-graph-search/findings-log.md#69-enterprise-memory-test-phases-1-to-3-recall-stays-flat-at-the-default-limit-access-holds-but-deletion-sharing-throughput-and-several-copies-need-work)). A replica that dies while holding the lease frees it after `BRAIN_PASS_LOCK_SECONDS`. Other replicas see a change to shared use cases within `BRAIN_SHARED_REFRESH_SECONDS`.

## Skill step tools (experimental)

A skill says what to do but names no tools, so an agent that reads one still has to find a tool for each step, and often picks a wrong one or skips a step ([finding 62](../eval_docs/knowledge-graph-search/findings-log.md#62-skills-can-be-linked-to-their-tools-without-authors-but-reading-a-skill-does-not-change-completion-today)). With `BRAIN_SKILL_LINKS_ENABLED=true`, reading a SKILL.md through `GET /api/skills/{name}/content`, and so through the gateway's `get_skill_content`, also returns `step_tools`:

```json
{
  "steps": [
    {"step": "Run a trial balance", "tool": {"route": "/ledgerline", "tool": "trial_balance"}},
    {"step": "lock the period", "tool": {"route": "/ledgerline", "tool": "lock_period"}}
  ],
  "you_used": [{"route": "/closeboard", "tool": "reconcile_account"}]
}
```

- `steps`: the skill split into clauses (on commas, semicolons and "then", at most `BRAIN_SKILL_LINKS_MAX_STEPS`). Each clause, after the skill's description, goes through the registry's own tool search, and the top tool is that step's tool. The links are stored per skill and made again when the skill's text changes. This part works with the brain off.
- `you_used`: with `BRAIN_ENABLED`, the learning pass also reads the caller's SKILL.md reads from the audit log (`registry_api_access` records) and keeps the tools they called after each read, until an idle gap or their next skill read. A tool in at least `BRAIN_SKILL_LINKS_MIN_SHARE` of the caller's own reads of the skill is listed.
- `others_used`: with sharing on as well, tools at least `BRAIN_SHARED_MIN_USERS` other callers used after reading the skill, in at least the same share of their reads, with how many callers.

With the brain on, a `worked_before` entry also names a `skill` whose linked steps use at least two of the entry's tools, so the agent can read the skill for the full procedure. Every tool passes the same access checks as search; a step whose tool the caller cannot see is listed without one, and a skill is named only if the caller could find it through search.

It stays off by default. In the live test, agents that read a skill missed about 0.8 fewer of its tools per task, but they read a skill on one task in eight and completion did not change. A short step searched with the skill's description often gets the description's tool, so several steps can share one ([finding 64](../eval_docs/knowledge-graph-search/findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool)).

## Requirements and limits

- A MongoDB-family storage backend (`documentdb` or `mongodb-ce`) and `AUDIT_LOG_MONGODB_ENABLED=true`. On the file backend the brain stays off and logs a warning.
- Callers whose tokens name a user. The brain neither records nor recalls for a caller whose username is empty or `anonymous`. Agents that share one service token look like one caller, and their tasks mix.
- The audit record says a call was authorised, not that it worked, so "succeeded" means "led to tool calls".
- The match depends on a pause between tasks. One caller running two tasks at once, or starting a new task within the idle gap, can have calls from one task remembered under the other.
- `report_outcome`, the `previous` argument and the feedback page from the design are not built. Shared use cases are built in part; see above.

## Routes

| Route | Who | What |
|---|---|---|
| `POST /api/brain/learn` | admins | Runs a learning pass now and returns its counts |
| `DELETE /api/brain/searches` | any caller | Deletes the caller's own search records, and with them their memory and their part of shared use cases; 503 with `Retry-After` if a pass holds the lease longer than `BRAIN_DELETE_WAIT_SECONDS` |
| `POST /api/brain/share` | admins | Runs a share pass now and returns its counts (shared use cases on) |
| `GET /api/brain/use-cases` | admins | Lists shared use cases with their callers, searches and tools as counts, never who searched (shared use cases on) |
| `DELETE /api/brain/use-cases` | admins | Deletes every shared use case; the next share pass rebuilds them from the searches kept (shared use cases on) |

The routes are registered only when `BRAIN_ENABLED` is true; the last three answer 404 unless `BRAIN_SHARED_ENABLED` is true too.

## Settings

All settings are listed in [unified-parameter-reference.md](unified-parameter-reference.md) and `.env.example`. On Helm, set them through the registry's `extraEnv`.

## Privacy

The searches collection (`brain_searches_<namespace>`) holds each caller's query vectors, use case vectors and hashed use case words, and the tools they used, for `BRAIN_SEARCH_RETENTION_DAYS` (a TTL index). A vector reveals less than the text and more than nothing. The word hashes are unsalted, so anyone who can read the collection can test whether a guessed word or id, such as a customer number, appeared in a caller's use cases. Only the brain's own repository reads the collection, and a caller can delete their history with `DELETE /api/brain/searches`.

Shared use cases (`brain_use_cases_<namespace>`) hold a mean vector, hashed word counts, tool counts and each contributing caller as a truncated, unsalted SHA-256 of the username, which someone who can read the collection could match against a guessed username. Deleting a caller's history also takes them out of shared use cases: each of their shared searches is subtracted from the use case it joined (a search keeps that use case's id), and their hashed name is removed from every use case, which also covers searches shared before searches kept the id. A use case left with nobody is deleted. Counts from searches shared before that id was kept stay in until an admin rebuilds with `DELETE /api/brain/use-cases`. What reaches another caller's agent is a use case id, tools that already exist, and counts.

Skill links (`brain_skill_links_<namespace>`) hold each skill's steps and the tools search ranked for them, nothing about callers. Skill reads (`brain_skill_reads_<namespace>`) hold, per audited SKILL.md read, the caller's username, the skill and the tools they called after it, for `BRAIN_SEARCH_RETENTION_DAYS`; deleting a caller's history deletes them too. What reaches another caller's agent from them is a tool and a count of callers.

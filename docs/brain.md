# Personal memory for search (brain)

The brain lets the registry remember, for each caller, which tools they went on to call after a search, and return those tools the next time the same caller searches for something similar. It is Phase 2 of the plan in [design/knowledge-graph-search.md](design/knowledge-graph-search.md), and it is off by default.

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

## How it learns

1. **Each search is recorded**: the caller's username, the time, and the query's vector from the search index's own embedding model. The query text is not stored.
2. **A learning pass matches calls to searches.** It reads the caller's MCP audit records (`audit_events`), which name the caller, the server path, the tool and the time of every authorised tool call through the gateway. Nothing in a call names the search that led to it, so the brain matches by time with a chain rule:
   - a search keeps the tool calls that follow it;
   - it also keeps the calls of later searches made within `BRAIN_CHAIN_GAP_SECONDS` of the caller's previous event, up to `BRAIN_CHAIN_MAX_SEARCHES` searches, so an agent that searches once per step of a task has the whole task remembered under the search that stated the goal;
   - the chain ends at any idle gap longer than `BRAIN_IDLE_SECONDS`, or `BRAIN_REPORT_WINDOW_MINUTES` after the search.
   A search whose chain led to calls is recorded as succeeded; one that led to none, as unused. The rule and its defaults come from the eval's [finding 39](../eval_docs/knowledge-graph-search/findings-log.md#39-the-designs-call-attribution-loses-multi-step-goals-a-chain-rule-keeps-them).
3. **A later search is compared with the caller's learned searches.** Past searches with a cosine similarity of at least `BRAIN_MIN_SCORE` count. A tool is returned once at least `BRAIN_INFERRED_MIN_OBS` of them led to it, most often used first.

Learning runs every `BRAIN_LEARN_INTERVAL_SECONDS`, and on demand through `POST /api/brain/learn` (admin only). Set the interval to `0` to learn only on demand, as the eval does.

## Requirements and limits

- A MongoDB-family storage backend (`documentdb` or `mongodb-ce`) and `AUDIT_LOG_MONGODB_ENABLED=true`. On the file backend the brain stays off and logs a warning.
- Callers whose tokens name a user. The brain neither records nor recalls for a caller whose username is empty or `anonymous`. Agents that share one service token look like one caller, and their tasks mix.
- The audit record says a call was authorised, not that it worked, so "succeeded" means "led to tool calls".
- The match depends on a pause between tasks. One caller running two tasks at once, or starting a new task within the idle gap, can have calls from one task remembered under the other.
- `report_outcome`, the `previous` argument, the feedback page and shared use cases from the design are not part of this phase.

## Routes

| Route | Who | What |
|---|---|---|
| `POST /api/brain/learn` | admins | Runs a learning pass now and returns its counts |
| `DELETE /api/brain/searches` | any caller | Deletes the caller's own search records, and with them their memory |

The routes are registered only when `BRAIN_ENABLED` is true.

## Settings

All settings are listed in [unified-parameter-reference.md](unified-parameter-reference.md) and `.env.example`. On Helm, set them through the registry's `extraEnv`.

## Privacy

The searches collection (`brain_searches_<namespace>`) holds each caller's query vectors and the tools they used, for `BRAIN_SEARCH_RETENTION_DAYS` (a TTL index). A vector reveals less than the query text and more than nothing. Only the brain's own repository reads the collection, and a caller can delete their history with `DELETE /api/brain/searches`.

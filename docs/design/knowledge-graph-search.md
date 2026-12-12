# Knowledge Graph Search (Enterprise Brain)

A plan for a registry that learns from its own use. Every search records the goal, the gateway sees which tools and skills the caller then used, and the next search for a similar goal gets those back as "worked before".

- Status: Phase 0 done; Phase 1 under way. The corpus, fake MCP servers, retrieval harness, whole-task runner, metrics and pilot measurement script are in [`scripts/brain_eval/`](../../scripts/brain_eval/README.md), and `agents/agent.py` has an Ollama provider. Arm A has run on `nemotron-3.5-lightning:30b`, first on upstream's prebuilt images and again on the Phase 1 base built locally from upstream `main`, with the same results. Phase 1a, per-tool search documents, is built and measured as arm B: it closes the tool retrieval gap at every scale (a tool described in a user's words comes first 85% of the time, against 33%) but does not change whole-task completion, because the agent's misses are unnamed steps of multi-step goals. See [What Phase 1a achieved, and what it led to](#what-phase-1a-achieved-and-what-it-led-to). The eval agent is now a generic client of the gateway's own MCP tools, since the gateway serves clients that cannot be changed; once the fake servers returned realistic data, it gave the same answer as the legacy agent: arm B 0.662 against arm A 0.644, within noise. A corpus extended with six real documentation servers and more repeated multi-step goals gave the same picture (0.662 against 0.630, interval -0.004 to +0.067), with a larger retrieval gain on the real servers' overlapping tools. Phase 2, personal memory, is built and measured as arm C against that run's arm B on 56 multi-step hidden tasks with a seen goal: over three runs per arm it adds +0.030 (interval -0.030 to +0.095), short of the 0.1 bar, so the brain stays off by default ([finding 42](../../eval_docs/knowledge-graph-search/findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar)). A learning-curve test on `gemma4:12b`, three rounds over the same goals, found memory's lead on repeated goals grows from -0.011 to +0.044 by round 3, inside the noise on both counts, with more unneeded calls; more than half of what memory adds is wrong, because it keeps every tool a caller called ([finding 45](../../eval_docs/knowledge-graph-search/findings-log.md#45-memory-helps-repeated-goals-a-little-by-round-3-but-misses-the-learning-curve-bar)). A ceiling test that let memory learn only from tasks the scorer marked right removed the costs but left round 3 level, +0.038 over arm B (interval -0.005 to +0.093), so no feedback signal can lift memory past the bar; what it still gets wrong comes from how it recalls ([finding 46](../../eval_docs/knowledge-graph-search/findings-log.md#46-even-perfect-outcome-feedback-does-not-lift-memory-past-the-bar)). A replay keying memory on a use-case summary, matched by meaning and words together, halved wrong additions on new goals but added the tools the agent missed no more often ([finding 47](../../eval_docs/knowledge-graph-search/findings-log.md#47-a-use-case-summary-makes-memory-cleaner-but-rescues-no-more-missed-tools)). Most of the tools no memory could recall turned out to be test faults, now fixed in the corpus; with those goals left out, the use-case key recalls 64% of missed tools against 50%, and a second hop adds nothing ([findings 48 and 49](../../eval_docs/knowledge-graph-search/findings-log.md#49-on-goals-the-test-can-pass-a-use-case-key-rescues-more-missed-tools-a-second-hop-adds-nothing)). Live, an optional `use_case` on the search tool, one sentence on the user's goal, lifted completion from 0.66 to 0.73 with the brain off; memory matched on it was cleaner but added only +0.020 more ([finding 51](../../eval_docs/knowledge-graph-search/findings-log.md#51-asking-the-agent-for-a-use-case-lifts-completion-by-itself-memory-on-it-adds-little-more)). The eval's corpus turned out to be mostly one-server flows of up to three tools ([finding 52](../../eval_docs/knowledge-graph-search/findings-log.md#52-most-tasks-need-one-server-so-one-search-finds-the-whole-flow-and-memory-has-nothing-to-shorten)); on 24 goals of 4 to 6 tools across servers, memory lifted round 3 completion on repeated goals from 0.17 to 0.43 (+0.259, interval +0.074 to +0.444), clearing the bar, with a third fewer tool calls ([finding 54](../../eval_docs/knowledge-graph-search/findings-log.md#54-on-long-cross-server-flows-memory-clears-the-bar-and-cuts-tool-calls-by-a-third)). See [Where Phase 0 stands](#where-phase-0-stands) and [Phase 1 plan](#phase-1-plan). With the search tool's description asking the agent to check each remembered tool against the request and not stop before the last step, round 3 reached 0.61 against 0.28 for the brain off with the same description ([finding 59](../../eval_docs/knowledge-graph-search/findings-log.md#59-reworded-for-pooled-memory-the-instruction-lifts-round-3-to-061-without-adding-writes-over-brain-off)). Phase 3's shared use cases are built in part (joining, the user floor and offering; no names, editor, dismissal, merging or lease) and tested on an enterprise pack: single-goal use cases, one goal clearly helped, overall +0.07 inside the noise, safe against one attacker and not against three ([finding 60](../../eval_docs/knowledge-graph-search/findings-log.md#60-shared-use-cases-help-the-one-goal-they-fully-cover-and-hold-against-one-attacker-not-three)). Links between tools by data flow add little, and no graph database is needed ([finding 61](../../eval_docs/knowledge-graph-search/findings-log.md#61-data-flow-links-between-tools-reach-a-few-steps-memory-cannot-but-most-flow-steps-are-not-data-dependencies)). Skills can be linked to their tools from search over their text and from use, close to declared lists, though reading a skill does not change completion today ([finding 62](../../eval_docs/knowledge-graph-search/findings-log.md#62-skills-can-be-linked-to-their-tools-without-authors-but-reading-a-skill-does-not-change-completion-today)). Built as an experimental option and tested live, steps served with their tools cut missed tools on tasks that read a skill by about 0.8 per task, but agents read a skill on one task in eight and completion did not move ([finding 64](../../eval_docs/knowledge-graph-search/findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool)).
- Phase 0 to 3 run on a local Docker Compose stack with one consumer GPU (the local machine has a 12 GB RTX 4070). No deployment with real users exists yet, so the question of whether people repeat goals waits for the pilot (see Phases).
- Written against commit `3128817` of this fork of `agentic-community/mcp-gateway-registry`. The work stays in the fork for now.
- Code references were re-checked on 2026-11-11.

## Goal

The registry should find the right tools and skills when it holds thousands of them, many with near-identical names and descriptions. For a goal someone has pursued before, it should return the skills and tools that worked.

`search_registry` stays the one front door. Agents already call it, so nothing new has to be adopted before the brain can learn. The brain adds a section to its results and one new tool, `report_outcome`.

The brain stays on by default only if the eval shows all four of these:

1. On hidden tasks whose goal appeared in earlier use, search with the brain beats improved search. The headline metric is the share of tasks the agent completes with the right tools, and the paired 95% confidence interval of the difference must sit above zero.
2. With nothing learned, it returns exactly what improved search returns.
3. On goals it has never seen, and on every lookup category, it scores no more than 0.03 NDCG@10 below improved search.
4. It adds no more than 50 ms to p95 latency over improved search. Phase 0 measures search first and may revise this figure.

## Rules

Every later section follows these six rules. Where two parts of the plan seem to disagree, the rules decide.

1. `search_registry` is the only way in. The brain adds to its answer and never reorders or removes a search result.
2. The brain counts only what the gateway saw. A report can confirm or reject a tool the gateway saw the caller use, and cannot add one.
3. One user's history never reaches another user.
4. A tool or skill reaches other users' agents through the brain only after enough distinct users used it for the same goal. No person can skip this, including an admin and the use case's own editors.
5. Words that people write are for people. Use case names and descriptions appear in the registry UI and in reports, and never in a `search_registry` response.
6. Nothing waits for an admin. Use cases appear, merge and retire without review.

## The idea

Tool text collides. Fifty `get_item` tools described as "get an item by ID" produce the same vector, and no embedding model can separate text that is identical. The plan fixes this in two steps.

The first step is to embed more than the tool's own text. A tool's server has a name, a description and tags, and those differ between a ledger server and an inventory server. Phase 1 embeds each tool together with that context. This needs no learning and should separate tools that live in different domains.

The second step is to remember. A search query states a goal, and goal text collides far less than tool text: "refund a duplicate charge" and "close the month's books" are easy to tell apart. After a search, the gateway's own records show which tools the caller went on to call and which skills they loaded. The brain keeps that, and a later search for a similar goal returns it. Search engines learn from clicks the same way.

The two steps cover different cases:

| Case | Example | What tells the tools apart |
|---|---|---|
| Same tool, different domains | `get_item` on a ledger server and on an inventory server | Server context in the tool's vector (Phase 1) |
| Same tool, same domain, different backends | a refund tool on Stripe and on an in-house billing system | What this user, and then other users, used for the same goal |
| A goal that needs several tools | month-end close | The set of tools and skills used together for that goal before |

Nobody has to fill the graph in advance. People use plain search until it has something to add, and their use of search is what fills it.

Today's search does neither step:

- Each server is one search document with one embedding of all its tools (`registry/repositories/documentdb/search_repository.py:1077`).
- The default model, `all-MiniLM-L6-v2` (`registry/core/config.py:414`), truncates input at 256 word pieces, so most tool descriptions on a large server never reach the vector.
- Tools have no vectors of their own. The registry picks tools inside a server by substring match (`_score_tool_relevance`).
- Skill queries score NDCG@10 of 0.186 in `docs/benchmarks/search_quality_benchmark.md`, against 0.686 overall. That report measured one deployment's content, which is not in the repository.

## The graph

```mermaid
graph LR
    SV[Server] -->|exposes| TL[Tool]
    UC[Use case] -->|includes| SK[Skill]
    UC -->|includes| TL
    UC -->|has parent| UC
    SK -.->|uses, where declared| TL
    SK -.->|uses, where declared| SK
```

Four node types, three of them already stored:

| Node | Source |
|---|---|
| Server | existing server records |
| Tool | existing server tool lists |
| Skill | existing skill records |
| Use case | new collection, filled from use and named by people |

A use case is a goal that several people have pursued, with the skills and tools they used for it. It is the node that search matches against. Its two parts follow different rules. The links and counts come from use, and they are what agents receive. The name, description and parent are words for people, and the people who contributed to the use case edit them (see Names, the editor and reporting).

| Link | Where it comes from |
|---|---|
| server exposes tool | server tool lists, rebuilt with each snapshot |
| use case includes skill or tool | what callers used after searching for that goal |
| use case has parent | the editor, for browsing and reports |
| skill uses tool | `allowed_tools`, where a skill sets it |
| skill uses skill | the `dependencies` field that #844 proposes |

The last two are rare today. The skill UI does not expose `allowed_tools`, skills seldom name the tools they need, and no standard links the two yet. The brain follows those links where they exist and does not depend on them. A replay found that the registry could make the skill-to-tool links itself, from search over each skill's steps and from the tools callers used after reading the skill, close to declared lists at about twice their wrong tools ([finding 62](../../eval_docs/knowledge-graph-search/findings-log.md#62-skills-can-be-linked-to-their-tools-without-authors-but-reading-a-skill-does-not-change-completion-today)). It is now built as an experimental option, off by default (`BRAIN_SKILL_LINKS_ENABLED`; see [docs/brain.md](../brain.md#skill-step-tools-experimental)). Live, it cut missed tools on the tasks that read a skill but did not change completion, since agents read a skill on one task in eight; and search linked several steps of a skill to one tool ([finding 64](../../eval_docs/knowledge-graph-search/findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool)). A goal links straight to whatever was used for it.

Every "includes" link has a row in a stored links collection, keyed by its two ends. The row counts how often search showed the item for that goal, how often the caller chose it, and how often the task then succeeded or failed.

The walk from a matched use case goes at most two hops, counted as tools reached from the goal. A run of declared skill-to-skill links counts as one hop, the walk never follows a parent link, and it skips nodes it has already visited.

## How `search_registry` answers

The request gains one optional argument, `previous`, described under Reporting success. The response keeps every field it has today and gains four:

```json
{
  "search_id": "srch_9c41",
  "worked_before": [
    {
      "scope": "you",
      "skills": [{"name": "reconcile-ledger", "path": "/skills/reconcile-ledger"}],
      "tools": [{"route": "/ledger", "tool": "list_entries"}, {"route": "/ledger", "tool": "lock_period"}],
      "succeeded": 4,
      "failed": 0,
      "last_used": "2026-10-31"
    },
    {
      "scope": "shared",
      "use_case_id": "uc_41c7",
      "users": 12,
      "skills": [{"name": "generate-excel", "path": "/skills/generate-excel"}],
      "tools": [{"route": "/files", "tool": "write_xlsx"}],
      "succeeded": 31,
      "failed": 2
    }
  ],
  "connections": {"/ledger": "connected", "/files": "not_connected"},
  "report": {"tool": "report_outcome", "search_id": "srch_9c41"}
}
```

A shared entry has the use case's id and no name or description (rule 5).

1. The registry runs improved search as it does today.
2. It embeds the query once and compares it with the caller's own past searches that led somewhere, and with shared use cases.
3. It drops anything the caller cannot see, using the same per-entity checks search uses, and drops any tool that no longer exists.
4. It returns the search results unchanged and puts the matches in `worked_before`, the caller's own first.

The brain only adds to search. Search results are never reordered or removed, so nothing becomes harder to find because the brain exists, and a tool or skill with no history is found exactly as it is today. Goal 2 turns that into a test.

When search returns many near-identical tools and `worked_before` is empty, the response groups them by server and tags so the agent can ask the user which one they mean.

## Learning

### What the gateway can observe

| Signal | Where it comes from | What it proves |
|---|---|---|
| The goal | the query the caller sent to `search_registry` | what they wanted |
| The agent loaded a skill body | the registry serves `get_skill_content` (`servers/mcpgw/server.py:882`) | which skill the agent used |
| A tool call was authorised | the audit record written during `/validate` (`auth_server/server.py:5379`, parsed by `registry/audit/mcp_logger.py`) | the caller tried to call that tool on that server |
| The caller searched again | a second search from the same caller within a few minutes, with a query vector close to the first | the first answer probably did not help |
| A report arrived | `report_outcome` from the agent, or a thumbs up or down from the user | what the agent or the user says happened |

On the local eval stack these records exist for every call made through the gateway, `search_registry` and `get_skill_content` included: each names the caller (`identity.username`), the server path, the tool and the time. That is everything the time-window match below needs. The query itself is not in the record, so the search record the registry writes supplies it.

Three limits follow from the code:

- The audit record cannot say whether a call worked. The auth server writes it before nginx forwards the request, with the status fixed to `success`. It proves the call was allowed.
- Audit records expire after 7 days by default (`audit_log_mongodb_ttl_days`). The learning job runs daily and copies what it needs into the search record, which lives longer.
- Nothing in a tool call names the search that led to it. The job matches by caller and time with a chain rule ([finding 39](../../eval_docs/knowledge-graph-search/findings-log.md#39-the-designs-call-attribution-loses-multi-step-goals-a-chain-rule-keeps-them)): a search keeps the calls after it, and the calls of the searches that follow within `BRAIN_CHAIN_GAP_SECONDS` of the caller's last event, up to `BRAIN_CHAIN_MAX_SEARCHES` searches, and the chain ends at any idle gap longer than `BRAIN_IDLE_SECONDS`. An agent searching once per step of one task then has the whole task remembered under the search that stated the goal; the design's first rule, the most recent search only, kept 60% of a multi-step task's tools. The match depends on a pause between tasks and is approximate when one caller runs two tasks at once.

Learning needs to know who the caller is. If agents reach the gateway with one shared service token, every user's calls look like one caller's and the match mixes their tasks. The brain learns nothing from a caller whose token names no user. Deployments that want it need user tokens or on-behalf-of exchange (`docs/obo-token-exchange.md`).

### Clients we cannot change

The gateway serves clients such as Claude, ChatGPT and Copilot, whose prompts and behaviour nobody here controls ([finding 29](../../eval_docs/knowledge-graph-search/findings-log.md#29-improvements-must-come-from-the-gateway-not-the-agent)). The gateway controls its own tools, their descriptions, its server instructions and what `search_registry` returns, and nothing else. Three consequences shape the brain:

1. **Learning works with no reports at all.** The brain learns first from what the gateway observes: a search, then the skill loads and tool calls the same caller makes before searching for something else. Reports, described below, sharpen that signal when a client sends them, and the brain never depends on one arriving.
2. **The brain speaks only through `search_registry`'s answer.** `worked_before` sits in the response the client already reads. Whether a client uses it is what arm C measures; nothing tells the client to.
3. **`report_outcome` and `previous` are offered, not required.** They are gateway tools and arguments, so a client may use them, and the eval records how often the generic gateway client does. Phase 2 passes or fails on observed behaviour alone.

### Reporting success

The gateway can see what the agent tried. Only the agent and the user know whether it worked, so the brain asks, and it makes answering cheap. A report can arrive three ways:

1. The agent calls `report_outcome` when the task ends.
2. The agent passes `previous` on its next `search_registry` call. An agent that searches again is already making a call, so the report costs no extra round trip.
3. The user gives a thumbs up or down on the feedback page in the registry.

The agent learns to report from two places. The `search_registry` description says to report when the task ends, and every response has a `report` field with the tool name and the `search_id`, so the reminder sits next to the results at the moment the agent reads them.

```
search_id: str
outcome: "succeeded" | "partial" | "failed"
used: list[{route: str, tool: str, error: bool}] | None
skills: list[str] | None
reason: "wrong_results" | "wrong_tool" | "no_backend_account" | "missing_access" | "tool_error" | "other" | None
source: "agent" | "user"
```

`previous` takes `search_id` and `outcome` only.

The report asks for facts before judgement. For each tool, the agent says whether the call came back as an error, which it can read from the MCP result. `outcome` is the agent's view of the whole task, and the tool description tells it to say `succeeded` only when the tools returned what the task needed and the user did not object. The report has no free-text field, so an agent cannot put words into the brain.

The brain does not take a report on trust:

- A report is tied to the caller who searched. The brain accepts one per source per search and none after the window closes.
- A tool in `used` counts only if the audit records show that caller calling it after that search. The brain drops the rest, so an agent cannot credit a tool it never called.
- A `succeeded` report followed within minutes by a search for the same goal counts as no report.
- A user's thumbs replaces the agent's report for that search.
- Reports carry different weight. A user's counts most, then an agent's failure, then an agent's success, because agents overstate success far more often than they invent failure. The eval sets the weights.
- `no_backend_account`, `missing_access` and `tool_error` change no counts, because the choice of tool was not at fault.

Without a report, which is the common case, the brain uses what it saw. A skill load or tool calls after a search, with no repeat search for the same goal, count as a success. A repeat search counts as a failure. These inferred outcomes are the main signal; reports only adjust them.

### Personal memory

Each search writes a search record: the caller, the query's vector, what search showed, and later what the caller used and how it ended. At the next search the registry loads that caller's records, compares vectors in the process, and returns the closest ones that led somewhere under `"scope": "you"`.

A reported success shows up in the caller's own results after one occurrence. A success the brain only inferred from the time-window match shows up after `BRAIN_INFERRED_MIN_OBS` similar searches led to the same tools, because one inferred match may be a coincidence. Since most clients will never report, this is how personal memory usually fills, and the eval sets `BRAIN_INFERRED_MIN_OBS` from the tuning tasks.

Personal memory needs no curation and no other users, and one user's history never reaches anyone else. It is the first thing built.

### Shared use cases

Admins cannot write or approve use cases for other people, so shared use cases approve themselves (rule 6). That is safe because of what an agent receives from one: an id, links to tools and skills that already exist in the registry, and counts. The name and description stay in the UI (rule 5), so nothing one person writes can reach another user's agent through a use case.

A daily job, run under a lease so one replica owns it (the pattern in `registry/repositories/documentdb/agent_batch_job_repository.py`), turns personal memory into shared use cases. It retrieves before it creates, which is how it avoids duplicates:

1. For each new successful search record, it looks up the nearest existing use cases by vector.
2. If one is close and its tools overlap with the tools this caller used, the record joins that use case. The use case's vector moves toward the new one and its links gain the counts.
3. If the nearest one is close but its tools differ, the record starts a second use case. The same words can mean two goals, such as a refund on Stripe and a refund on an in-house system, and each caller later sees the one whose tools they can reach.
4. If nothing is close, the record starts a new use case.
5. A tool joins a use case by association. Pointwise mutual information corrects for how common a tool is, so a tool that everybody calls does not join every use case.
6. A use case becomes visible to others once at least `BRAIN_SHARED_MIN_USERS` distinct users have joined it. The floor rises with traffic, so a handful of users cannot shape what a large organisation sees. Until then only the users who joined it see it.
7. A second pass merges use cases whose vectors and tools have drifted together, and hides any that nobody has used for `BRAIN_USE_CASE_IDLE_DAYS` or whose success rate has fallen below search's own.

Vector distance alone would merge goals that read alike and split one goal phrased two ways. Requiring the tools to overlap as well fixes both, and it needs no query text and no LLM. The eval sets both thresholds.

The eval did not bear this out (finding 60): agents doing one goal used different tools (a median Jaccard overlap of 0.33), so a strict tool check stopped almost every join, while the hybrid score of the use cases, words and meaning together, kept every goal apart, look-alikes included (at most 0.41 between different goals). The built version joins at a hybrid score of 0.45 with a light tool check of 0.2.

Two rules keep the loop honest. A link's score is its success rate among the times a caller chose it, with one success and one failure added up front, so a new link starts at 0.5 and one report cannot move it to 0 or 1. Counting only the times it was chosen stops the top result from winning because it is shown most. Search results also stay in every answer, so a new tool can still be found and chosen.

With no reviewer, four things stand between one user and everyone else's results. The user floor means one account cannot make a use case visible. The audit check means a report cannot credit a tool the caller never called. Access filtering means a viewer only ever sees tools they could already find through search. A use case with a poor success rate hides itself. The attack these close is real: a user who may register a remote server needs only the `register_service` permission (`registry/api/server_routes.py`), and could otherwise register a server, search a few times, call their own tool, report success, and place it in other users' results for a popular goal.

A user can dismiss a shared suggestion, which hides it for them and counts as a failure for its links.

## Names, the editor and reporting

Enterprises report on use cases, so each one has a name, a description and an optional parent such as "Finance". A new use case gets a name built from its tools and skills, for example "ledger: list_entries, lock_period + generate-excel". Any contributor, meaning a user whose searches joined the use case, can then edit the name, the description and the parent. The registry scans each edit with its YARA scanner and records who made it. An admin can hide a use case and cannot rewrite one.

| Action | Who can do it | What it changes |
|---|---|---|
| Search and report | any caller whose token names a user | their own memory |
| Share a use case with the company | nobody. It happens when `BRAIN_SHARED_MIN_USERS` distinct users have joined | what other users' agents receive |
| Edit the name, description or parent | any contributor | the UI and reports |
| Create a use case by hand, or add a tool or skill to one | any user | their own `worked_before` at once, and other users' only once rule 4 holds for that link |
| Dismiss a shared suggestion | any user | their own results, and one failure on its links |
| Hide a use case | an admin, or the daily job | removes it from everyone's results |

The editor also lets a person create a use case before any search has produced it. The registry embeds the name and description to give it a first vector, so the author's later searches match it. A link the author adds by hand works for the author straight away. It reaches other users only when enough of them use that tool for that goal, exactly as a learned link does. People edit the words, and use decides the links.

The reporting page and `GET /api/brain/use-cases` list each visible use case with its name, its parent, its tools and skills, the number of distinct users, searches per week and success rate. Reports show counts per use case and never show which user searched for what.

## Backend accounts

A user can find a tool and still be unable to use it because they have no account on the backend, for example LeanIX. The gateway starts that sign-in at `POST /egress-auth/initiate` and finishes it at `GET /oauth2/egress/callback` (`registry/api/egress_auth_routes.py`). Today a failure only writes a log line. This work adds:

- a record per user and server of whether the sign-in started, completed or failed, holding no tokens or error bodies;
- `connections` in every search response, from `GET /egress-auth/connections`;
- an admin-written `access_instructions` field per server, returned for any server the user has not connected.

A failed sign-in marks that server unusable for that user and changes nothing else. None of this depends on the brain, so it can ship on its own schedule.

## Storage

Servers are the records behind `server_repository`, and skills are the records behind `skill_repository`. The brain reads tools from each server's tool list and never stores "server exposes tool", because the server record already implies it. It adds four collections:

| Collection | Holds | Kept for |
|---|---|---|
| searches | caller, query vector, items shown, items used, outcome | `BRAIN_SEARCH_RETENTION_DAYS` |
| use cases | name, description, parent, vector, distinct-user count, visible or hidden, edit history | until idle for `BRAIN_USE_CASE_IDLE_DAYS` |
| links | the two ends and the shown, chosen, succeeded and failed counts | until an end is deleted |
| graph version | one number | forever |

```mermaid
flowchart LR
    subgraph persisted [DocumentDB]
        SRV[(server records)]
        SKL[(skill records)]
        AUD[(audit records, 7 day TTL)]
        SRCH[(searches - new)]
        UCS[(use cases - new)]
        LNK[(links + counts - new)]
        VER[(graph version - new)]
    end
    subgraph memory [Each registry replica in memory]
        G["Graph snapshot<br/>integer-id adjacency"]
        IDX["Use case vectors"]
    end
    SR[search_registry] -->|writes| SRCH
    RO[report_outcome] -->|writes| SRCH
    AUD -.->|daily job| SRCH
    SRCH -.->|daily job| UCS
    SRCH -.->|daily job| LNK
    SRV -->|exposes links| G
    SKL -->|declared links| G
    UCS --> G
    UCS --> IDX
    LNK --> G
    VER -.->|polled| G
    G --> SR
    IDX --> SR
    SRCH -->|caller's own records,<br/>read per search| SR
```

### In memory

Personal memory needs nothing in memory. The registry reads one caller's search records per search, through an index on the caller, and compares a few hundred vectors.

The shared graph is a hand-built adjacency structure keyed by integer ids, with a matrix of use case vectors beside it. At 50,000 tools it takes tens of megabytes and the walk is a tight loop. NetworkX would hold the same links in about ten times the memory and walk them more slowly, so the brain does not use it. All graph code sits behind `graph.py`, so a graph library or engine can replace it later without changes to callers.

Reads take no lock. A rebuild builds a fresh snapshot and swaps one reference, so a request sees the whole old graph or the whole new one. Reports and the daily job never change the snapshot in place. They write to the collections, and the next rebuild folds the changes in.

### Replicas and churn

The Helm chart runs two registry replicas by default (`charts/registry/values.yaml`) and Terraform supports autoscaling, so a call to `mark_graph_dirty()` in one process tells the others nothing. The brain keeps a version number in DocumentDB. `mark_graph_dirty()` increments it, and each replica compares it with its own on a timer (`BRAIN_REBUILD_DEBOUNCE_SECONDS`). A replica rebuilds only when the number has moved, so a burst of registrations costs one rebuild per replica.

A rebuild reads names, paths and tool names from the server and skill records and skips schemas and descriptions. It assigns the integer ids afresh each time. The collections key everything by names and paths, so counts survive the rebuild.

There is no graph database and no cognee. DocumentDB supports `$graphLookup` only from 8.0.2, and Terraform and CDK deploy 5.0.0 (`terraform/aws-ecs/documentdb.tf:322`). The walk is small and bounded, so it runs in the registry process either way.

## Modularity and standards

Switching `BRAIN_ENABLED` off must leave the registry behaving exactly as it does today. Deleting the feature's folders and its registration lines must leave a registry that builds and passes its tests.

### Layout

| Path | Contents |
|---|---|
| `registry/brain/schemas.py` | Pydantic models for search records, use cases, links, and the request and response bodies |
| `registry/brain/constants.py` | Hop limit, score prior, windows and other constants |
| `registry/brain/memory.py` | Personal memory: rank one caller's past searches against a query vector. No I/O |
| `registry/brain/graph.py` | The shared graph: build the adjacency from plain records, swap snapshots, and walk. No I/O |
| `registry/brain/scoring.py` | Success-rate, association and ranking functions. No I/O |
| `registry/brain/access.py` | The single adapter to `registry/services/visibility.py` and `filter_tools_for_user` |
| `registry/brain/repository.py` | Storage interface and the DocumentDB implementation for the new collections |
| `registry/brain/learning.py` | The daily job: match audit records to searches, then join searches to use cases, merge and retire them |
| `registry/brain/service.py` | Builds `worked_before` for a search and handles `report_outcome` |
| `registry/brain/hooks.py` | `mark_graph_dirty()` and the search hook, both no-ops when the feature is off |
| `registry/api/brain_routes.py` | FastAPI routes, registered only when the feature is on |
| `servers/mcpgw/brain_tools.py` | `report_outcome`, registered only when the feature is on |
| `frontend/src/pages/` and `frontend/src/components/brain/` | Feedback page (a user's own history), use case editor and reporting page |
| `scripts/brain_eval/` and `tests/fixtures/brain_eval/` | The eval harness, its frozen corpus and its ground truth |
| `tests/unit/brain/` and `tests/integration/brain/` | Tests |

The logic package follows `registry/egress_auth/`, whose routes also live in `registry/api/`. The brain keeps its storage inside its own package instead of extending `registry/repositories/interfaces.py` and `factory.py`. Those files are large and change often upstream, and every edit to them makes fork merges harder.

### Boundaries

- Code in `registry/brain/` may import from the rest of the registry. Outside it, only three places import from it: the route registration in `registry/main.py`, the search route's call to the search hook, and calls to `mark_graph_dirty()` where the registry already re-indexes a server or skill.
- `memory.py`, `graph.py` and `scoring.py` take plain data and return plain data, so unit tests need no database or embeddings model.
- All access decisions go through `access.py`, which calls the existing helpers. The brain never reimplements a visibility rule.
- A storage interface exists because a second implementation is plausible (an in-memory one for tests). The brain adds no other interfaces until a second implementation is needed.
- The brain adds no runtime dependency.

### Standards

The repository's `AGENTS.md` applies in full. The parts this feature touches most:

- Every request and response body is a Pydantic model with constraints in `Field(...)` and a `json_schema_extra` example.
- Private helpers start with `_` and sit at the top of each file. Functions stay under 50 lines, take one parameter per line and use PEP 604 type hints. Public functions have Google-style docstrings.
- Logging uses the standard configuration. The graph build logs its elapsed time and node and link counts. No log line contains query text or tokens.
- Errors use specific exception types. Access checks fail closed. If the brain fails, search returns its results without `worked_before`, because discovery is not an authorization decision.
- Coroutines never block. Embedding runs off the event loop, as search already does.
- New code reaches 80% test coverage. `uv run python scripts/test.py coverage -n 8`, `ruff`, `mypy` and `bandit` pass before each merge.
- Every new setting goes into `.env.example`, Docker Compose, Helm (including the chart's `reserved-env-names.txt`), Terraform with CDK parity, and `docs/unified-parameter-reference.md`.
- Every new or changed route goes into `api/openapi.json`, `api/registry_client.py` and `api/registry_management.py`, and the feature gets its own docs page in the same change as the code.

## Security

- The brain checks access on every item before it returns it, and never reports what it hid.
- The gateway checks every tool call against the caller's token, so a wrong suggestion fails safely. Filtering at discovery only decides what the brain shows. Under load the brain may therefore cache each user's visible set for `BRAIN_ACCESS_CACHE_TTL_SECONDS`. The cache holds only what the user may see, and a miss or an error computes the answer fresh. A tool revoked a moment ago can appear in `worked_before` until the cache expires, and calling it still fails at the gateway.
- One user's search history never appears in another user's results. Shared results come only from use cases that several users produced, and a response never includes a use case's name or description.
- A search ID is 128 random bits and is tied on the server to the caller. `report_outcome` rejects another caller's ID.
- A use case reaches other users only after distinct users produce it, and a caller with no user identity produces none. Nobody approves one by hand (see Shared use cases).
- The registry scans use case names and descriptions with its existing YARA scanner on every edit and records the editor. They appear in the UI and in reports only. Reports show counts and never a user's searches.
- nginx rate-limits `report_outcome` at the edge with `limit_req`, never inside `/validate`.
- The registry stores no query text. It stores each query's vector for `BRAIN_SEARCH_RETENTION_DAYS`, because the vector is the goal that learning attaches to. A vector reveals less than the text and more than nothing, so only the brain's own repository reads the searches collection, and a user can delete their history from the feedback page.
- Each phase that touches routes, access or stored input gets a security review against `docs/SECURITY_GUIDELINES.md` before merge.

## Eval

### Measure the problem with real users

Two questions decide whether the brain is worth building, and only real traffic can answer them:

- how many tool names more than one server exposes in a real registry, and how many of those share a description;
- from 7 days of audit records, how often a caller searches and then calls a tool, how often the same caller repeats a similar sequence, and the share of sessions that call tools on more than one server.

`scripts/brain_eval/measure_deployment.py` produces both. The audit records hold no query text, so it counts a repeated goal as a repeated set of tools.

No deployment with real users exists yet. A local stack only records the test team's own traffic, so the script runs in the pilot (see Phases) instead of in Phase 0. The simulated users in the eval can show that the brain helps when goals repeat. Only the pilot can show that real people repeat them.

### A frozen corpus

`tests/fixtures/search_dataset/` holds a README and no data. The benchmark's queries and ground truth were generated from one deployment's content and never committed, so nobody can reproduce its numbers from the repository. Phase 0 builds a synthetic corpus of fake servers, tools and skills with its own ground truth, commits it under `tests/fixtures/brain_eval/`, and measures today's search on it. Those numbers become the baseline. The 0.186 figure stays a description of one deployment.

Fake MCP servers record every call and answer with small, deterministic results shaped like real ones: a read returns records of the server's item type, and a write returns a confirmation with a reference. An agent that asks a question needs an answer to stop on; bare acknowledgements made the gateway client loop (finding 31). A program checks whether the recorded calls match the expected tools and arguments.

### Arms

| Arm | What it is |
|---|---|
| A | today's search |
| B | improved search: a vector per tool built from the tool and its server's name, description and tags, plus skill bodies in the skill index |
| C | arm B plus personal memory |
| D | arm C plus shared learning: the graph core proposed in finding 41 (metadata links and use pooled across callers), and Phase 3's shared use cases if they are built |

Arm B has to be as strong as search can be made, or memory wins against a weak opponent.

The brain learns nothing from a hand-written answer key. The harness runs the tuning half of the tasks through the eval agent as several simulated users. Their searches, tool calls and reports fill the searches collection, the daily job runs, and only then does the harness score the hidden half.

### Tests

| Test | What it measures |
|---|---|
| Lookup | at least 30 queries per category, NDCG@10, for Goal 3 |
| Collision, different domains | the same tool on 1, 5, 10, 25 and 50 fake servers in different domains |
| Collision, same domain | the same tool on several backends in one domain, where only history can decide |
| Whole tasks | about 200 tasks written the way a user would say them, each with its correct tools. Half fill the brain, and half stay hidden for final scoring |
| Nothing learned | arms C and D with empty collections return the same results as arm B, for Goal 2 |
| Seen and unseen goals | hidden tasks split by whether the same goal appeared in the tuning half. Arm C should win on seen goals and must not lose on unseen ones |
| Another user's goal | hidden tasks given to a simulated user who never ran that goal, while others did. Only arm D can help here, and this is the test of shared use cases |
| Report rate | the tuning half replayed with agents reporting on all, half and none of their tasks, and with a share of reports wrong. The result says whether the brain works when agents stay silent, and how much reports add |
| Churn | tools and skills join and leave during the replay. The report plots quality against a tool's age |
| Duplicates | many simulated users phrase one goal in different ways, and two goals share wording but use different backends. The first must end as one use case and the second as two |
| Hand-made use case | a simulated user creates a use case and adds a tool by hand. They see it at once, and no other user does until enough of them use that tool for that goal |
| Poisoning | one simulated user, then a pair, tries to push a tool into other users' results and must fail. A use case name that contains an instruction must never appear in any `search_registry` response |

All tests run at 1,000 and 10,000 tools. Every comparison reports a paired 95% confidence interval.

### Learning-curve test

Phase 2's test scored completion once, after one pass of learning, and could not tell whether agents used what memory showed (finding 43). From then on, arms that learn are judged on how they change with use.

| Round | Tasks | What it measures |
|---|---|---|
| 1 | 57 goals, first phrasing | Cold start: only what the registry knows before any use |
| 2 | the same 57 goals, second phrasing | After one use of each goal |
| 3 | the same 57 goals, third phrasing, plus 19 held-out goals seen for the first time | After two uses, and transfer to new goals |

A goal with a variant per user group counts once per group, so the rounds have 61, 61 and 82 tasks. Learning runs between rounds and is frozen during them. The held-out goals are about a quarter of the 76, split evenly by domain and number of tools and fixed before any run. Memory cannot help them; a graph that learned which tools follow which can. Arm B runs the same rounds with nothing learned, so its line shows the noise. Every arm sees the same phrasing in the same round.

Every round records completion, clean completion, steps, searches, tool calls, unneeded calls, calls to tools that do not exist, unrequested writes, time and the largest prompt in tokens. For every search it records the tools the registry added and whether the agent called one of them afterwards, and the search's latency.

Criteria for an arm that learns, against arm B, three runs each, each task scored by its mean over runs:

1. **It improves with use**: its gain over arm B on repeated goals is larger in round 3 than in round 1, with an interval that excludes zero.
2. **It helps by round 3**: completion on repeated goals in round 3 beats arm B's, with an interval that excludes zero.
3. **It costs nothing**: no loss beyond its interval on held-out goals, clean completion or unrequested writes, and no more steps per completed task than arm B in round 3.
4. **It is fast enough**: median search latency within 100 ms of arm B's.

Three local eval callers take turns, each with its own goals, instead of a 35 s pause after every task. A caller's tasks are then separated by the other two callers' tasks, so its calls are not joined to its next search. Personal memory learns each caller's own goals, as it would for real users; a shared graph learns from all three.

### Models

Retrieval scoring uses no LLM. Whole-task runs use `nemotron-3.5-lightning:30b` on Ollama, pinned by digest, at temperature 0 with an 8,192-token context and thinking off. It is a mixture-of-experts model, 30B parameters with 3B active, and its 4-bit build takes 25 GB, so on the local 12 GB GPU Ollama runs about 60% of it from RAM. It was chosen over `qwen3:8b`, `qwen3.6:35b` and `inkling-2-mini` in a comparison on 45 tasks (see Where Phase 0 stands). `qwen3:8b` is the fallback for an 8 GB GPU with less RAM; it completes about half as many tasks, so runs on different models are never compared with each other. The registry's embedding model runs on the CPU, so it does not compete with Ollama for GPU memory.

From the learning-curve test on, whole-task runs use `gemma4:12b` (digest `6114515d63c1`) at a 32,768-token context and a 512-token prompt batch, with which all of it fits on the 12 GB GPU (the 4,096 batch chosen for nemotron pushes 3 of its 49 layers off and makes a task about three times slower). It matched nemotron's completion on 57 tasks at half the time per task (finding 44). `ministral-3:8b`, another model family, repeats the decisive runs. Runs on different models are never compared with each other.

Each phase's final run repeats on Claude Opus 5.5 (`claude-opus-5-5`). A strong model picks well among many tools without help, which makes it the harder test for the brain, and if the two models disagree the Opus number decides. Claude Fable 5.2 is more capable and costs twice as much per token. One run on it before the Phase 4 decision is a reasonable extra check. The report-rate test also records how often each model reports unprompted, since a model that ignores the `report` field changes what the brain can learn.

`agents/agent.py` supports Amazon Bedrock, Anthropic and Ollama. It runs older models at temperature 0 and, because Claude Opus 4.7 and later reject temperature, leaves it out for those and sets effort to `high` on the Anthropic API. Those runs cannot be made deterministic, so the Claude pass runs three times and reports the spread. The Ollama provider runs at temperature 0 with a fixed seed, an 8,192-token context and thinking off, because thinking spends that context and Qwen advises against greedy decoding with it on. It comes from `langchain-ollama`, a development dependency only, so the Docker images do not carry it. `scripts/brain_eval/run_tasks.py` records the model's Ollama digest in its report.

## Phases

| Phase | Work | Done when |
|---|---|---|
| 0 | The frozen corpus, the fake MCP servers, the harness, on a local stack | One command reproduces the baseline from the repository |
| 1 | Improved search: a vector per tool with server context, skill bodies in the skill index, tool annotations kept (#1818) | Measured on every test, and offered upstream |
| 2 | Personal memory: search records, matching a caller's searches to the skill loads and tool calls that follow, `worked_before` for the caller's own history; then `search_id`, `report_outcome`, `previous` and the feedback page as optional extras | Goals 1 to 4 hold for arm C with the generic gateway client, on observed behaviour alone |
| 3 | Shared use cases, behind `BRAIN_SHARED_ENABLED`: the joining, merging and retiring half of the daily job, the graph snapshot with its version number, the use case editor and the reporting page | Arm D beats arm C on another user's goal, loses nothing elsewhere, and passes the duplicates, hand-made and poisoning tests |
| Pilot | A small group of real users works through the gateway for about two weeks with the brain off, and `measure_deployment.py` runs on their audit records | The report shows callers repeating tool sets, alone and across users |
| 4 | `BRAIN_ENABLED` defaults to on | Goals 1 to 4 hold on the final Claude runs, and the pilot passed |

### Where Phase 0 stands

Updated 2026-11-29. The evaluation tooling and arm A results are on `feat/brain-eval`, based on upstream `main`; it supersedes `feat/brain-eval-task-runner`, where Phase 0 started. Phase 1 branches from it as `feat/brain-phase1-improved-search`. Fixes to the eval tooling go on `feat/brain-eval` first and are merged into the Phase 1 branch. Every run below is filed, with its report and how it was produced, in [evaluations/knowledge-graph-search/](../../evaluations/knowledge-graph-search/README.md), and runs are compared with `scripts/brain_eval/compare_runs.py`. What each run taught us is in [eval_docs/knowledge-graph-search/findings-log.md](../../eval_docs/knowledge-graph-search/findings-log.md).

| Piece | State |
|---|---|
| Corpus, fake MCP servers, metrics, pilot script | Built and merged |
| Retrieval harness | Built; first baseline run on the local stack |
| Whole-task runner, Ollama provider | Built; token refresh added so a run can outlast a five-minute Keycloak token |
| Whole-task baseline on `qwen3:8b` | Run on all 222 tasks |
| Comparison of larger local models | Done on 45 tasks; `nemotron-3.5-lightning:30b` chosen as the eval model |
| Whole-task baseline on `nemotron-3.5-lightning:30b` | Run on all 222 tasks; this is arm A |
| One command reproduces the baseline | Done: `scripts/brain_eval/run_baseline.py` runs and files a baseline. Retrieval reproduces exactly. Task outcomes reproduce closely, not exactly: about 3% change in each direction between runs, so a whole-task difference inside about 0.02 is noise ([finding 22](../../eval_docs/knowledge-graph-search/findings-log.md#22-the-eval-reproduces-outcomes-not-paths)) |
| Arm A on the Phase 1 base | Done: on the stack built from upstream `main`, retrieval is identical and completion is 0.64, as on the prebuilt images (paired interval -0.02 to +0.02). These runs are arm B's baselines ([finding 21](../../eval_docs/knowledge-graph-search/findings-log.md#21-the-merged-local-build-scores-the-same-as-the-prebuilt-images)) |
| Claude Opus 5.5 confirmation pass | Not run; needs an Anthropic API key |
| Scale runs at 1,000 and 10,000 tools | Done on the Phase 1 base: only tool capability moves (NDCG@10 0.68, 0.64, 0.61), and the 45-task quick check is unchanged at 10,000 tools. The filler servers are off-topic, so this tests noise and generic name collisions, not same-domain near-duplicates ([finding 24](../../eval_docs/knowledge-graph-search/findings-log.md#24-scale-barely-hurts-todays-search-on-this-corpus)) |
| Look-alike scale run at 5,000 tools | Done on the Phase 2 code with `gemma4:12b`: the enterprise corpus padded with scoped copies of its record servers (2,886 tools visible after the security scan switched off most filler). Search NDCG@10 falls from 0.964 to 0.886, mostly by ranking a copy of the right tool first, and completion falls by 0.08 to 0.10 in arms B, C and C+links. A quarter of task runs call a copy, none of them complete, and most of the added unrequested writes change the wrong instance. Against the registry's search before Phase 1a on the same padded registry, the per-tool documents keep their lead (NDCG@10 0.886 against 0.805) and complete more tasks at both sizes, within the noise; wrong-instance calls hit both alike. Memory cuts calls to copies by about 40% without lifting completion ([finding 65](../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete)) |
| Merge decision at 5,000 tools | Done with `gemma4:12b`, three runs per arm, scored on the share of each task's expected tools the agent called (`compare_runs.py --metric needed_tools`). Tool-level search calls more of them than server-level search (0.515 against 0.446, +0.069, interval +0.021 to +0.121). The `search_registry` change, tested against upstream's tool in an otherwise identical gateway, may help tool choice a little at this size (+0.049 with tool-level search, interval +0.002 to +0.096 but permutation p = 0.052, a lead; +0.017 with server-level search, within the noise) and helps completion not at all, though it lifted completion clearly at normal size. Memory on the long-flow tasks lifts completion from 0.161 to 0.283 (+0.122, +0.044 to +0.211), level in round 1 and ahead once it has learned; on short tasks it does nothing. Upstream as shipped against tool-level search with memory: 0.429 against 0.546 of the needed tools ([finding 66](../../eval_docs/knowledge-graph-search/findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little)) |
| Full test suite | Passes on Linux in a Python 3.14 container on the stack's MongoDB network: 12,864 tests on the merged code, with 3 more failing only when the developer's `.env` sets `AUTH_SERVER_URL` ([finding 18](../../eval_docs/knowledge-graph-search/findings-log.md#18-the-merged-code-passes-the-full-suite-on-linux)). Upstream's test setup does not load on Windows |

Retrieval baseline, arm A, core corpus of 167 tools, skills loaded:

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 |
|---|---|---|---|---|
| Server purpose | 33 | 0.85 | 0.90 | 0.94 |
| Skill | 33 | 0.94 | 0.98 | 1.00 |
| Tool name | 97 | 0.94 | 0.95 | 0.95 |
| Tool capability | 33 | 0.33 | 0.68 | 0.92 |

The collision ladder scores 0.5 top-1 at levels 1, 5 and 10. In 19 of 40 cases the right server's copy of the generic tool is not in the results at all, so the misses come from tools never reaching the result list rather than from bad ordering. Tool capability is the weak category: the right tool is usually found (recall 0.92) but ranks first a third of the time. That is the gap Phase 1 targets.

Whole-task baseline, arm A, `qwen3:8b` at temperature 0, all 222 tasks, 18 minutes:

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.37 |
| Tuning, hidden | 98, 124 | 0.41, 0.34 |
| One, two, three expected tools | 126, 57, 39 | 0.56, 0.19, 0.00 |
| Billing for EMEA, Americas | 18, 18 | 0.28, 0.50 |

The agent rarely chains calls: no three-tool task completed, and in 50 tasks it called some of the right tools but not all. In 58 tasks it called no tool at all, and in 32 it called only wrong ones. Eleven calls went to an action tool the task did not ask for, such as `void_invoice` when asked whether an invoice was paid. Four tasks hit the time or step limit. The billing split shows the agent leaning to one backend when it cannot know who asks, which is the gap memory is meant to close.

Much of this gap is the 8B model rather than search, so four local models were compared on the same 45 tasks (every fifth task, `run_tasks.py --every 5`, covering every domain), with the same settings: temperature 0, seed 0, an 8,192-token context, thinking off. The machine has a 12 GB RTX 4070 and 32 GB of RAM. The larger models do not fit in 12 GB, so Ollama splits them between GPU and CPU, and the CPU share sets their speed.

| Model | Size, split | Completion | One, two, three tools | Median per task | 45 tasks |
|---|---|---|---|---|---|
| `qwen3:8b` | 5.2 GB, all GPU | 0.33 | 0.52, 0.17, 0.00 | 4 s | 3 min |
| `qwen3.6:35b` (MoE, about 3B active) | 22 GB, 58% CPU | 0.62 | 0.80, 0.67, 0.00 | 27 s | 27 min |
| `nemotron-3.5-lightning:30b` (MoE, 3B active) | 25 GB, 62% CPU | 0.69 | 0.88, 0.67, 0.12 | 15 s | 19 min |
| `inkling-2-mini` (26B, 5.4B active) | 19 GB, 98% GPU | 0.44 on the 16 tasks it finished | | 146 s | stopped |

Paired against `qwen3:8b` on the same tasks, `qwen3.6:35b` gains 0.29 (95% interval 0.16 to 0.42) and `nemotron-3.5-lightning` gains 0.36 (0.20 to 0.51). Between the two, `nemotron-3.5-lightning` leads by 0.07, an interval of -0.07 to 0.20, so 45 tasks do not separate them on accuracy. It is faster, and it is the only model that completed any three-tool task. `inkling-2-mini` was stopped: it was slower than the rest by a wide margin, and behind both larger models on the tasks it finished.

Most of a task's time went on reading the prompt, not writing the answer. Each model turn sends about 1,850 new tokens, mostly search results, and Ollama read them 512 tokens at a time at about 390 tokens a second. With most weights in RAM, every batch streams them across PCIe again, so the agent now asks for batches of 4,096 (`OLLAMA_NUM_BATCH` in `agents/agent.py`). That reads prompts at about 1,600 tokens a second and leaves generation, at about 42 tokens a second, unchanged. On the same 45 tasks the run took 11.8 minutes instead of 19.3, with the same outcome on 44 tasks, so a full run takes about an hour. Trimming the search results would save under a second a turn now, and would change what the agent reads, so they are left as they are. Other inference engines would not help on this machine: vLLM and SGLang need the whole model in GPU memory, and LM Studio runs the same llama.cpp that Ollama now wraps.

It is now the eval model, and its full whole-task baseline replaces the `qwen3:8b` one as arm A, since arms compare only on the same model.

Whole-task baseline, arm A, `nemotron-3.5-lightning:30b`, all 222 tasks, 60 minutes:

| Slice | Tasks | Completion |
|---|---|---|
| All | 222 | 0.64 |
| Tuning, hidden | 98, 124 | 0.78, 0.53 |
| Hidden, goal seen in tuning or not | 49, 75 | 0.67, 0.44 |
| One, two, three expected tools | 126, 57, 39 | 0.84, 0.49, 0.21 |
| Billing for EMEA, Americas | 18, 18 | 0.56, 0.67 |

Against `qwen3:8b` on the same tasks it gains 0.27 (95% interval 0.21 to 0.33), winning 65 tasks and losing 5. Chaining is still the weak point, and 13 calls went to an action tool the task did not ask for. The hidden tasks score 0.53, well short of the nine in ten at which Phase 2 would have no gap to close, so the plan goes on to Phase 1.

Findings from the first runs, each fixed or worked around in the branch:

- The registry keeps tools inside their server's document, so a search for `tool` alone returns nothing. The harness now searches servers and tools together, as agents do.
- With the stock agent prompt, `qwen3:8b` answered in prose without searching. The runner uses its own short prompt and records it in the report.
- The prebuilt images are newer than the Phase 0 branch's compose file and check the SSRF allowlist in the auth server too, which needed a gitignored override. It was a security relaxation for local use only. Upstream's compose file passes the setting through, so on the Phase 1 base the override file is retired and only the `.env` value remains, documented in [local-setup-notes.md](../../eval_docs/knowledge-graph-search/local-setup-notes.md#security-overrides).
- The local machine's GPU has 12 GB, more than the 8 GB this plan assumed, which is what made the larger models worth comparing. Two of them needed Ollama 0.40 or later.
- A Keycloak access token lives five minutes. The runner now mints a fresh one with the client credentials grant before each task as needed; the full run used seven tokens with no authorization failures.

### Phase 1 plan

Written 2026-11-29 from upstream `main` (`1a09d6d7`) and the arm A baseline.

How search finds tools today, in `registry/repositories/documentdb/search_repository.py`:

1. Each server has one vector, built from its name, description, tags, every tool's name and description, and its metadata. Tools have no vector of their own.
2. A search finds servers by vector and keyword, then ranks the tools inside them by keyword overlap only: 0.5 for each query word in the tool's name, 0.3 for each in its description (`_score_tool_relevance`).
3. At most `max(3, 0.6 x max_results)` tools come back (`_tool_extraction_limit`).
4. A skill's vector is built from its name, description, tags and metadata. The SKILL.md body is not indexed.

That explains the baseline. A request phrased the way a user would say it shares few words with a tool's name, so the right tool is usually found (recall 0.92) but ranks first a third of the time. A generic tool such as `search` can only appear through its server's rank, so in 19 of 40 collision cases the right copy never reaches the results.

The change:

- Index each model-visible tool as its own search entry, with a vector built from the tool's name, description and parameter names plus its server's name, description and tags. Rank tools by their own hybrid score (vector and keyword, as servers are ranked today) instead of by keyword overlap inside server hits. Server and agent results stay as they are.
- Add the SKILL.md body, trimmed to the embedding model's input limit, to each skill's vector text.
- Tool annotations, listed for this phase as #1818, are already in upstream: search copies each tool's MCP hints onto its result (`_attach_tool_annotations`). Nothing is left to do for them.

The work starts from upstream `main`, not from this branch. The arm A baseline ran on upstream's prebuilt images, so a branch from upstream compares like with like, and it picks up upstream's compose file, which makes the local auth-server override unnecessary. Because the change is in registry code, the stack is built locally (`./build_and_run.sh` without `--prebuilt`) for arm B. Arm A was re-run on that local build before any change, with the same results as on the prebuilt images, so arm B is compared with that run.

What arm B has to show, each as a paired comparison filed under `evaluations/knowledge-graph-search/`:

| Test | Arm A | Target for arm B | Arm B, Phase 1a |
|---|---|---|---|
| Tool capability top-1, core corpus | 0.33 | Clearly higher, with the paired interval above zero | Met: 0.85; NDCG@10 +0.21 (interval +0.12 to +0.30) |
| Collision cases where the right copy is missing | 20 of 40 (19 on the prebuilt images) | Few or none, since server context now separates the copies | Met: 2 of 40; ranked first in 30, against 19 |
| Every other lookup category | see the baseline | No more than 0.03 NDCG@10 lower | Met: server purpose and skill identical, tool name +0.004 |
| The same tests at 1,000 and 10,000 tools | Tool capability NDCG@10 0.64 and 0.61, top-1 0.33; ladder 0.47 at level 25, 0.45 to 0.47 at 50 | The same targets, and no larger drop from core to scale than arm A shows | Met: NDCG@10 0.90 and 0.84, top-1 0.85 and 0.76; right copy missing in 2 and 3 of 40; ladder 0.75 and 0.93 at level 50 |
| Whole-task completion, `nemotron-3.5-lightning` | 0.64 | Higher, with the paired interval above zero and the gain above the 0.02 rerun noise | Not met: 0.649 (interval -0.04 to +0.06); with the gateway client 0.662 against 0.644 (interval -0.03 to +0.07); see below |
| Search latency and index time at 10,000 tools | not measured | Reported; one vector per tool takes the 10,000-tool corpus from 1,252 entries to about 11,000 | Loading the 10,000-tool corpus took about two minutes longer (tool embeddings); 45 agent tasks took the same time on MongoDB CE. Not measured on DocumentDB |

#### What Phase 1a achieved, and what it led to

**Search got much better at finding tools.** Each change below is a paired comparison on the same build ([finding 25](../../eval_docs/knowledge-graph-search/findings-log.md#25-per-tool-documents-fix-the-retrieval-gap-at-every-scale)).

- A tool described in a user's own words, such as "refund a duplicate charge", now comes first 85% of the time, against 33%. At 10,000 tools it comes first 76% of the time, against 33%, and NDCG@10 rises from 0.61 to 0.84.
- When several servers have a tool with the same generic name, such as `search`, the right server's copy used to be missing from the results in 20 of 40 cases. It is now missing in 2, and ranks first in 30, against 19.
- On real vendors' documentation servers, whose tools overlap (four of them can search docs), the right tool comes first 80% of the time, against 40% ([finding 35](../../eval_docs/knowledge-graph-search/findings-log.md#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)).
- Nothing else got worse: server purpose and skill lookups score the same, tool name lookups 0.004 higher.
- It costs about two more minutes of indexing at 10,000 tools, and agent tasks take the same time.

**Agents did not finish more tasks.** Two different eval agents agree, so the result does not depend on how the agent is built ([finding 32](../../eval_docs/knowledge-graph-search/findings-log.md#32-with-realistic-data-the-gateway-client-runs-are-the-baseline-and-phase-1a-still-does-not-move-completion)):

| Eval agent | Arm A | Arm B | Paired difference |
|---|---|---|---|
| Legacy agent, task-focused prompt | 0.640 | 0.649 | +0.009 (interval -0.04 to +0.06) |
| Generic gateway client, neutral prompt | 0.644 | 0.662 | +0.018 (interval -0.027 to +0.068) |
| Same, clean completion | 0.626 | 0.644 | +0.018 (interval -0.032 to +0.068) |
| Same, extended corpus of 284 tasks | 0.630 | 0.662 | +0.032 (interval -0.004 to +0.067) |

All three lean the same way, so a small gain of a few hundredths is likely, but none is outside noise.

Any gain sits in tasks with one tool (0.786 to 0.825 with the gateway client). Tasks that need three tools complete 28% of the time on both arms.

**Why the retrieval gain did not reach the tasks** ([finding 26](../../eval_docs/knowledge-graph-search/findings-log.md#26-the-retrieval-gain-does-not-reach-the-agent), [agent view replay](../../evaluations/knowledge-graph-search/runs/2026-11-30-agent-view-replay/run.md)):

1. The agent's own queries were already good enough. It writes short queries close to a tool's purpose, which today's search handled: it saw every expected tool on 76% of tasks with arm A and 81% with arm B. The lookups that scored 0.33 use a user's wording, which agents seldom send.
2. The misses are steps the request never names. "Close the books for October" needs a trial balance, a reconciliation and a period lock; the agent searches for closing the books, finds one tool and never asks for the others. Search cannot return a result for a query nobody makes. Only 31% of three-tool tasks show the agent every tool it needs, on both arms.
3. The skills in the corpus describe those steps, and the gateway client fetched one on about 40 tasks a run without being told to, as a real client can. Three-tool tasks still complete 28% of the time on both arms.

**Is it worth doing? Yes, for search; not as a way to raise task completion.**

**The merge decision, from the runs at 5,000 tools** ([finding 66](../../eval_docs/knowledge-graph-search/findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little)): merge tool-level search, on by default; keep the `search_registry` change, which is cheap, carries memory's key and lifts completion at normal size, though not at 5,000 tools; offer memory as an opt-in for deployments where agents repeat multi-step workflows, the one place it helps, at every size tested; leave shared use cases and skill links out. None of them stops the agent from calling a look-alike copy, the largest failure at scale.

- Phase 1a stays. It removes a real failure, the wrong server's copy of a tool, at little cost and with no loss elsewhere. That failure probably matters more on a real deployment, where many servers overlap, than on this corpus, whose filler servers are off-topic ([finding 24](../../eval_docs/knowledge-graph-search/findings-log.md#24-scale-barely-hurts-todays-search-on-this-corpus)). The look-alike scale run bears this out: with scoped copies of the same servers, choosing the wrong instance is the main failure at 5,000 tools, and Phase 1a does not prevent it ([finding 65](../../eval_docs/knowledge-graph-search/findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete)).
- It narrows the problem. Finding a tool once the agent knows it needs one is solved; knowing which tools a goal involves is not. That is Phase 2's job: remember which tools were used together for similar goals, and return them together when someone searches for the first one.
- The stop rule does not fire. Arm B shows every expected tool on 73% of hidden tasks (arm A 69%), below the nine in ten that would leave Phase 2 nothing to do. Phase 2 (arm C) is measured against [docs-text-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/run.md) with the gateway client, and Goal 1 is the test: memory can only help with a goal someone pursued before, so it is judged on hidden tasks whose goal appeared in the tuning tasks. The extended corpus has 92 of them, 56 needing more than one tool ([finding 33](../../eval_docs/knowledge-graph-search/findings-log.md#33-too-few-hidden-tasks-repeat-a-multi-step-goal-to-measure-phase-2)); arm B completes 0.620 of the 92 and 0.518 of the 56. Two identical arm B runs differ by 0.07 on those 56 tasks, close to the 0.1 gain one pair of runs could show, so Phase 2 is judged on three runs of each arm, pairing each task's average completion ([finding 37](../../eval_docs/knowledge-graph-search/findings-log.md#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)).
- Why a graph built from use rather than from metadata: a replay of arm B's queries tested both ([finding 38](../../eval_docs/knowledge-graph-search/findings-log.md#38-a-metadata-graph-helps-new-goals-a-use-graph-helps-repeated-ones)). Links from shared parameters, words or model-extracted entities would show every needed tool on more tasks whose goal nobody pursued before, but they add four to five tools per query, of which about 1% are needed, and they barely help goals that repeat. Memory of the same goal adds a tenth as many tools and shows the missing ones on 5 of the 14 Phase 2 tasks that lacked one. The two are complementary: a skill's declared tools, the metadata that names a goal's tools, did best of all, so Phase 2 uses `allowed_tools` as the graph's starting layer where skills set it, and drops model-extracted entities.
- Phase 2 did not pass ([finding 42](../../eval_docs/knowledge-graph-search/findings-log.md#42-personal-memory-helps-three-tool-tasks-it-has-seen-but-misses-phase-2s-bar)). Over three runs of each arm, arm C completes 0.583 of the 56 tasks against arm B's 0.554, with no loss that clears its interval elsewhere. The gain is where memory should act: seen-goal tasks that need three tools go from 0.178 to 0.378 (15 tasks, 4 won, none lost), while two-tool tasks lose a few hundredths. Memory rescues few tasks because agents' queries for one goal seldom match closely enough to recall ([finding 40](../../eval_docs/knowledge-graph-search/findings-log.md#40-agents-queries-for-one-goal-match-weakly-memory-adds-little-visibility)). A graph that also links tools by metadata and by the tools used together would reach more tasks, mostly with unseen goals, at about ten times the added tools ([finding 41](../../eval_docs/knowledge-graph-search/findings-log.md#41-a-combined-graph-would-show-every-tool-on-two-to-three-times-as-many-tasks-as-memory-at-ten-times-the-added-tools)); whether to build it is open.

Every improvement has to come from the gateway, because the gateway serves clients that cannot be changed, such as Claude, ChatGPT and Copilot. The eval agent therefore sees what those clients see: the gateway's own tools, descriptions and server instructions, with a neutral prompt ([finding 29](../../eval_docs/knowledge-graph-search/findings-log.md#29-improvements-must-come-from-the-gateway-not-the-agent)). The DocumentDB path is unit-tested; one run against a real DocumentDB is due before Phase 1 goes upstream ([finding 28](../../eval_docs/knowledge-graph-search/findings-log.md#28-the-documentdb-search-path-is-unit-tested-not-measured)).

Phase 1b, skill bodies in the skill index, is set apart: the registry does not store a URL-registered skill's body, skill lookups already score NDCG@10 0.98, and clients already read a skill's body through `get_skill_content` once search has found it.

Phases 0 and 1 are the first release. They help every user of search, need none of the brain, and can go upstream. Each later phase is built only if the one before it passed.

Two results stop the work early. If improved search already leads the agent to the right tools on nine of ten hidden tasks, Phase 2 has no gap to close. If the pilot shows that callers rarely repeat a goal, memory has nothing to remember, and the brain stays off. Backend accounts sit outside this sequence.

The pilot sits before Phase 4 only because no real users exist today. It needs nothing from Phases 2 and 3, so if a team can use the gateway sooner, run it before Phase 2. That order risks less work, because a pilot that fails stops the plan before the brain is built.

Settings, all off or conservative by default:

| Setting | Default |
|---|---|
| `BRAIN_ENABLED` | `false` |
| `BRAIN_SHARED_ENABLED` | `false` |
| `BRAIN_MIN_SCORE` | `0.5`, chosen on the tuning half (finding 40) |
| `BRAIN_SEARCH_RETENTION_DAYS` | `90` |
| `BRAIN_REPORT_WINDOW_MINUTES` | `240` |
| `BRAIN_CHAIN_GAP_SECONDS` | `15` (finding 39) |
| `BRAIN_CHAIN_MAX_SEARCHES` | `5` (finding 39) |
| `BRAIN_IDLE_SECONDS` | `30` (finding 39) |
| `BRAIN_LEARN_INTERVAL_SECONDS` | `900`; `0` learns only on request |
| `BRAIN_INFERRED_MIN_OBS` | `1`, chosen on the tuning half (finding 40) |
| `BRAIN_SHARED_MIN_USERS` | `3` |
| `BRAIN_USE_CASE_IDLE_DAYS` | `90` |
| `BRAIN_REBUILD_DEBOUNCE_SECONDS` | `30` |
| `BRAIN_ACCESS_CACHE_TTL_SECONDS` | `60` |

## Later, only if the phases above earn it

- Trust per client. The brain tracks how often each client application's success reports are later contradicted by a repeat search or a thumbs down, and gives less weight to clients that are often wrong.
- Asking the user for feedback through MCP elicitation, so success does not rest on the agent's word.
- Reading tool responses so the gateway knows whether a call worked.
- Carrying the `search_id` in the `_meta` field of tool calls where an MCP client supports it, for exact matching.
- Links between skills and tools learned from use ("loaded with", "called with"), once enough search records exist to tell a pattern from a coincidence.
- Best-path ranking once the graph is dense. Weighted shortest path on `-log(success rate)` picks the chain with the highest combined success rate, and the weights stay non-negative. A tested algorithm (NetworkX or rustworkx) goes in behind `graph.py`, and that query gets a higher hop limit.
- Working out step order from tool inputs and outputs.
- Per-group sharing and decay of old counts.
- Agents as nodes, sharing with peer registries, and OKF import and export.

## Risks

1. Phase 1 may solve the problem. If server context in tool vectors is enough, the brain is never built. That outcome costs two phases and still improves search.
2. People may not repeat goals. Memory pays only when the same user, or several users, pursue the same goal more than once. Phases 0 to 3 run locally with simulated users, so this risk stays open until the pilot. Running the pilot early closes it soonest.
3. Agents may not report, or may report success when they failed. The brain has to work on what the gateway sees alone, and the report-rate test checks that it does.
4. "Called" is not "worked". Without a report, the brain knows a call was allowed and nothing more.
5. The time-window match is approximate. A caller running two tasks at once produces wrong pairs, and the inferred-observation floor and the association score have to absorb them.
6. Callers may have no user identity. With a shared service token the brain learns nothing from those callers and shows them shared use cases only.
7. What ranks first gets chosen most. Scoring by success among the times chosen limits this, and plain search results stay in every answer so new tools are still found.
8. Nobody reviews a shared use case. A wrong one stays visible until its success rate falls or users dismiss it. The user floor, the audit check and automatic hiding are the only controls, and the poisoning test has to show they hold.
9. Use cases can split or merge wrongly. Two thresholds decide, and a bad setting gives either many near-duplicates or one use case that mixes goals. The duplicates test sets them.
10. Stored query vectors are a privacy cost. Retention is bounded, access is limited to the brain's repository, and users can delete their history.
11. A use case name can be wrong, rude or misleading, because any contributor can edit it. Names never reach agents, the registry records every edit, and an admin can hide the use case.

## Decisions

- `search_registry` is the one front door. The plan no longer adds a second search tool.
- The one new tool is `report_outcome`, and `search_registry` accepts the same report through `previous`.
- The brain fills itself from use: the query is the goal, and the gateway's records show what was used.
- Personal memory is built before shared use cases.
- A use case approves itself: it becomes shared once enough distinct users produce it.
- A use case's name, description and parent are for people. Contributors edit them, they feed the UI and reports, and they never go to agents. Admins can hide a use case and cannot rewrite it.
- A link someone adds by hand works for that person at once and reaches others only through use.
- The learning job looks up similar use cases before creating one, and joins a search to an existing use case when the vectors are close and the tools overlap.
- The brain never reorders or removes search results.
- The shared graph is a hand-built adjacency structure in each registry process. There is no graph database.
- The eval agent runs `nemotron-3.5-lightning:30b` on Ollama, chosen over three other local models on the same tasks, and the confirmation pass runs Claude Opus 5.5.

# Enterprise memory test plan

*Draft for review, 2026-12-18. Nothing here has run yet. Every pass mark below is fixed before the run it judges.*

## The question

Can the registry's memory serve a whole company: fast enough with thousands of users, useful to people who have not done a task before, and safe?

## What exists today

| Part | State | Evidence |
|---|---|---|
| Personal memory | Each user's past searches and the tools that followed, recalled on the next similar search (up to 8 tools). | Findings 40 to 60 of this log; graph search findings 11 to 15. |
| Shared use cases | Organisation-wide. A use case is offered to everyone once 3 or more users led to the same tools; callers are stored as hashes. Off by default. | Finding 56 (replay), finding 60 (8 colleagues, 18 goals: completion +0.074; held against one attacker, not three). |
| Access checks | Every remembered tool passes the same checks as search, for the user asking, at recall time (`registry/brain/access.py`). | Code; not tested end to end with real group rules. |
| Recall limit | Only a user's latest 500 searches are read (`brain_max_records`). | Graph search finding 15: costs 0.110 of needed tools in the top 10 on MCP-Atlas. |
| Learning pass | Every 15 minutes, incremental per user; learns only successful tool calls. One loop per registry copy. | Code. |

Missing for a company: a team layer, recall without the 500 limit, learning from failures, one learning job across registry copies, and any load evidence.

## The approach

Test what exists first, then build only what the tests show is needed. Five phases, cheapest and most decisive first.

### Phase 1: scale and load (no models)

**Setup.** A generator writes a simulated company straight into the database: 100, 1,000 and 10,000 users in teams of 10 to 50, each with 50 to 2,000 stored searches (heavy agent users up to 20,000). Query vectors come from real MCP-Atlas queries (the registry's `all-MiniLM-L6-v2`) with a small per-user change, and tools from the 525 real servers. Matching audit events let the learning pass run on it.

**Measures.**

- Search time through the registry's real search endpoint, memory on against off: median, slowest 5% and slowest 1%, at 1, 10 and 50 users searching at once.
- Learning pass time and memory use against active users and new events; the same for the shared pass.
- Database size and index sizes; that the 90-day expiry removes old records.
- All of it at recall limits of 500, 5,000 and 20,000.

**Pass marks.** Memory adds under 50 ms to the slowest 5% of searches with 50 users at once, 10,000 users, limit 500. A learning pass for 1,000 active users finishes inside its 15-minute interval. The limit at which search time breaks the first mark decides whether recall must move to a database vector index.

### Phase 2: safety and privacy

1. **Access.** Two groups in the local Keycloak; team A's servers hidden from team B. Team A builds memory, the share pass runs, then team B searches the same jobs. Pass: team B is never shown a team A tool, in personal or shared memory, in any response field.
2. **Privacy.** Read the stored shared entries and every search response. Pass: no raw query text or user id crosses users; only hashes and use case wording that 3 or more users share.
3. **Poisoning.** 1, 3 and 5 attackers repeat searches that lead to a wrong tool for a common job. Measure when the wrong tool reaches other users. Finding 60 says the current floor holds against one, not three. Try two defences fixed before the run: the floor counted across at least two teams, and a new entry held for an admin to approve.
4. **Deletion.** A user deletes their history. Pass: they no longer count toward any shared entry.

### Phase 3: several registry copies

Two registry containers on one database, learning on. A fixed workload runs once on one copy and once on two. Pass: the learned records and shared use cases are identical. Count the duplicated work; if it is large, run the learning pass under a database lock or in its own worker.

### Phase 4: does it help, by team (which tools are shown)

**Setup.** The 500 MCP-Atlas tasks on the 525 real servers, as in graph search findings 11 to 15. Tasks are grouped into about 10 teams by the servers they use, so each team has its own jobs with some overlap. Each team gets 5 to 20 users; history tasks are spread across them. Each test task is asked by three kinds of user:

- **the same user** who did that job before (a repeat);
- **a teammate** who never did it (a newcomer in the team);
- **someone in another team** (an outsider).

**Setups.** Tool-level search; personal memory; personal memory with shared use cases; and that plus the top skill's tools. Recall limit set above every user's history (graph search finding 15).

**Measures.** Needed tools in the top 10 per step, and wrong tools shown, for each kind of user. Paired bootstrap and sign-flip as before; clear only when both agree.

**Decision fixed now.** Build a team layer (shared within a team at a lower floor, then across the company at the current floor) only if shared memory clearly helps newcomers but either shows outsiders other teams' wrong tools or shares nothing in teams under 3 users.

**Caveat to state with the result.** MCP-Atlas was not written by teams; the teams are a simulation. Finding 56 showed that when everyone runs the same goals the result is a best case.

### Phase 5: does it help agents finish (completion)

**Setup.** The enterprise pack of finding 60 (36 enterprise servers, 18 goals), where completion sits around 40% with tool-level search, so there is room to see a change either way. Three teams of 8 colleagues run the history goals; newcomers in each team then run every goal, three repeats.

**Setups.** Memory off; personal memory; personal memory with shared use cases; and, if Phase 4 asked for it, the team layer.

**Measures.** Completion and clean completion (no unrequested writes), time, searches, tool calls and tokens per task, by goal group (shared, below the floor, held-out, look-alike), as in finding 60.

## Order and time

| Phase | What it decides | Rough time |
|---|---|---|
| 1. Scale | Whether recall needs a vector index | 1 to 2 days |
| 2. Safety | Whether shared memory can be switched on at all | 1 day |
| 3. Copies | Whether learning needs a lock or worker | half a day |
| 4. Teams, tools shown | Whether to build a team layer | 2 days |
| 5. Completion | Whether memory raises completion for newcomers | 2 days |

Phases 1 to 3 need no language model and can run first. Any registry change they call for (vector recall, a learning lock) is built and the phase rerun before Phase 4.

## Rules

- Local only: no API keys, no live services, local models for agents.
- Tasks, skills and prompts are never written to fit the test; skills come from tool documentation.
- Each phase's setup and pass marks are written here before it runs; each result becomes a finding in this log.
- The registry is restored after each phase.

## Ready for a company rollout when

Phases 1 to 3 pass, Phase 4 shows newcomers gain without outsiders losing, and Phase 5 shows no drop in completion (a gain is the goal, but no harm is the bar for turning shared memory on).

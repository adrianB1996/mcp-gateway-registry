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

## Phases 1 to 3 as run, fixed before the runs (2026-12-18)

Common setup: the local stack (`brain-eval-*`), memory on, the 525 real servers registered. Synthetic users and audit events are written straight into the database, tagged so they can be removed afterwards; real test callers are new local machine accounts (`memload-*`), so every search goes through the real login, nginx and search endpoint. The registry is restored after each phase. One PC: timings are compared memory on against off on the same machine; absolute numbers will differ on production hardware.

Synthetic searches are built from the registry's own tool embeddings: 300 "jobs", each a real tool and its embedding, and each search a job's vector with a small random change, the job's tool as what was used, and a use case. Background users each hold 50 learned searches.

### Phase 1 runs

1. **History size.** Search time (`POST /api/search/semantic`, with a use case, 10 results) for callers holding 0, 500, 5,000 and 20,000 learned searches, at recall limits 20,000 and 500, plus memory off. 100 searches each, one at a time, the same queries for every caller.
2. **Users at once.** 1, 10 and 50 callers searching together, each holding 500 learned searches, limit 500, with 10,000 background users (500,000 searches) in the database. The same with no history, and with memory off.
3. **Database size.** 10 callers at once with 0, 1,000 and 10,000 background users.
4. **Learning pass.** 100 and 1,000 active users, each with 10 new searches and 3 tool calls after each in the audit log, with the background users present; one learning pass started by `POST /api/brain/learn`, timed.
5. **Share pass.** Shared memory on; one share pass over 1,000 users' learned searches, timed.
6. **Expiry.** The 90-day expiry index exists, and searches dated 91 days back are removed by the database.

**Pass marks.** (a) At limit 500, memory adds at most 50 ms to the slowest 5% of searches with 50 callers at once and 10,000 background users. (b) A learning pass for 1,000 active users finishes in under 15 minutes, its interval. (c) Expired searches are removed. The history-size runs have no mark: they show where the time goes as history grows.

### Phase 2 runs

1. **Access.** Two new groups: team A may use 5 real servers, team B 5 others. Three team A callers build memory on their servers (searches through the real endpoint, tool calls in the audit log), with shared memory on and a share pass. Pass: team B callers searching the same jobs are shown no team A tool, in `worked_before` or anywhere in the response. Then one team A caller is moved to team B. Pass: their own memory no longer shows team A tools.
2. **Privacy.** Pass: the stored shared use cases and every search response hold no raw query text and no username of another user.
3. **Poisoning.** For one job, 5 honest callers use the right tool; then 1, 3 and 5 attackers search the same job and use a wrong tool. After a share pass, a new caller searches it. Recorded: from how many attackers the wrong tool is offered. Expected from the 3-user floor: from 3. The two defences named above (a floor across teams, admin approval) do not exist in the code; they are not tested here.
4. **Deletion.** A caller who counted toward a shared use case deletes their history (`DELETE` on their own history), then a share pass runs. Pass: they no longer count toward it.

### Phase 3 run

The same synthetic workload (200 users, 10 new searches each with audit calls) is learned twice from the same starting state: once by one learning pass, once by two passes started at the same time on the same database. Pass: every search ends with the same outcome and the same tools used, and the shared use cases (shared memory on) have the same tools and counts. Recorded: the time and the duplicated work.

### Results of phases 1 to 3 (2026-12-18)

In [finding 69](findings-log.md#69-enterprise-memory-test-phases-1-to-3-recall-stays-flat-at-the-default-limit-access-holds-but-deletion-sharing-throughput-and-several-copies-need-work). Against the pass marks:

| Pass mark | Result |
|---|---|
| (a) memory adds at most 50 ms at the slowest 5%, 50 callers at once | Not measurable on this PC: search alone times out at 50 callers. At one caller memory adds about 0.06 to 0.14 s, more than the mark. |
| (b) learning pass for 1,000 users under 15 minutes | Pass: 6.8 s. |
| (c) expired searches removed | Pass. |
| Access: no team sees another team's tools; a moved user loses them | Pass: 0 of 16 and 0 of 16. |
| Privacy: no raw text or other usernames | Pass. |
| Poisoning: from how many attackers the wrong tool shows | From 3, as expected. |
| Deletion: a deleted user stops counting toward shared use cases | Failed; passes since the fix in finding 70 (at once, no rebuild). |
| Several copies: same memory as one copy | Personal memory: pass. Shared memory failed (duplicated use cases, double counts); passes since the pass lease in finding 70. |
| Share pass keeps up with a backlog (not a pass mark; found in phase 1) | 11,500 waiting searches took 24 passes; since the batched share pass in finding 70, 2 passes. |

Not covered: a production-sized machine and 50 or more callers at once; phases 4 and 5.

# Knowledge-graph tool search: what we tested and what we found

*Plain-language summary, 2026-12-18, updated 2026-12-22 with the Claude agent test. The details, numbers and statistics are in [findings-log.md](findings-log.md); the plan each test was fixed in is [plan.md](plan.md).*

## The question

When an AI agent needs a tool, it asks the registry to search. Would a knowledge graph of the registry (servers, tools, skills and how they relate) help agents find the right tool and finish more tasks than the search we already have?

## The short answer

**No, not compared with what the registry already has.** The graph found the right *server* better than plain search, and it beat plain search on real multi-step tasks. But almost all of that gain came from skills linked to their tools, which the registry already has, and the registry's memory plus its top skill did better than the graph. The rich parts of the graph made results worse. Agents did not finish clearly more tasks with it: in the last test, Claude agents on 36 live MCP-Atlas tasks passed 23 with shared memory over graph search, 22 with shared memory over tool-level search and 25 with the needed tools handed over (findings 26 and 27). Graph search needed fewer searches, 2.3 against 3.0 a task.

**Recommendation:** do not adopt the graph. Take two small ideas from it into the registry instead (see "What to take from this"), and fix the problems the tests found in the registry itself.

## What we compared

| Setup | What it is |
|---|---|
| Tool-level search | The registry's search today: matches the request against each tool's text. |
| Tool-level search with memory | The same, plus the registry's memory: for each user, which tools were used after similar searches before. |
| Graph search | A graph built by a local model from every server, tool and skill: what each server is for, its system, capabilities and domain, and which tools each skill uses. Search scores a tool on its own text, its server's context and the skills that list it. A later version also learns from use (feedback). |

For agent tests, graph search ran behind the real gateway, under the same tool name and with the same result counts as the registry's search, so the agent could not tell them apart.

## How we tested

1. **Which tools are shown (retrieval).** Fixed lookups with known right answers, on a small enterprise corpus (187 tools) and on the same corpus padded to 5,000 tools with look-alike copies (sandbox and regional copies of the same servers).
2. **Real multi-step tasks.** 250 MCP-Atlas tasks on 525 real servers (5,011 tools). Memory and the graph both learned from 250 other "history" tasks first. Measured: how many of the tools each task needs were in the top 10.
3. **Agents finishing tasks.** A local model (`gemma4:12b`) did 44 enterprise tasks through the gateway, three times with each search. Measured: completion, calls to the wrong copy of a server, time, searches.
4. **AppWorld** (a benchmark of 9 apps with real end-state checks) was set up to give the final completion test. Local models could not finish its tasks, so it was dropped (below).

Every comparison was paired task by task, with a bootstrap interval and a sign-flip test; a difference counts only when both agree.

## What we found

| Test | Result |
|---|---|
| Small corpus, same embedding model | Tie overall (0.960 against 0.961). Graph clearly better at finding the right server (+0.08). |
| 5,000 tools with look-alike copies | Graph clearly **worse** overall (0.847 against 0.886). Still better at finding the server (+0.22), but it often put a sandbox copy of the right tool first. |
| MCP-Atlas, needed tools in the top 10 | Tool-level search 0.146; graph 0.455; memory 0.515 (offline, full history). |
| What the graph's MCP-Atlas gain is made of | Mostly the skills: without them the graph falls to 0.213. The extracted per-tool details made it worse, as in every test. |
| MCP-Atlas live through the gateway | Memory plus its top skill 0.615 against graph 0.455, clearly ahead on new and on repeated tasks. |
| Agents on 44 tasks at 5,000 tools | No clear difference on anything. Every setup completed 5 to 8% of tasks. The graph's rule for "prefer the main copy" did not clearly cut calls to the wrong copy. |
| AppWorld pilot | Three local models in six settings each completed 0 of 20 practice tasks. They change some app state but give up or loop, even with 100 turns. |

What this means in plain words:

- **The useful part of the graph is the skill-to-tool link.** A skill that matches a request lifts the tools it lists, even when those tools' own descriptions do not match. The registry already stores skills with their tools, so it can do this without a graph.
- **The server layer helps pick a server.** Knowing what a server is for found the right server clearly better in both retrieval tests.
- **The detailed ontology hurts.** The per-tool actions a model extracted are short phrases that match sibling tools as well as the right one, so they pushed the wrong tools up in every tool-ranking test.
- **Memory is strongest on repeated work**, and it was held back by a 500-search recall limit (below).

## How sure are we: the review of our own tests

Before the recommendation we went back over every test for fairness. What we found:

1. **The MCP-Atlas skills were written from the history tasks.** That helps every setup that uses skills (the graph, and memory plus top skill) against those that do not. Between the graph and memory plus top skill it is fair: both used the same 26 skills.
2. **"Memory plus top skill" is assembled by the test, not returned by the registry.** It shows the memory's tools, then the tools listed by the top skill the registry's skill search returns. An agent could get both from the registry today, but would have to read the skill. The registry does not merge them into one answer yet.
3. **The live memory was handicapped.** The registry recalls only a user's latest 500 searches; the history had 1,081. With the full history, memory alone (0.515) also beat the graph (0.455). So this does not change the conclusion; it makes it stronger.
4. **One split was chosen after seeing results.** "Graph is ahead on new tasks" first came from a split picked afterwards. It was then rechecked live with the groups fixed in advance: the graph beats memory alone on new tasks, but loses to memory plus top skill.
5. **Lookups were reused for diagnosis.** The retrieval lookups were used twice to explain results, so later graph designs (the "prefer the main copy" rule) were never tested on fresh lookups, only in the agent test, which had little power.
6. **The agent test at 5,000 tools gave the two searches unequal answers.** The registry listed every keyword-matched tool inside each server; the graph listed 3. The counts of servers, tools and skills matched. This was fixed afterwards, but that run predates the fix. With 5 to 8% completion it cannot show which way it tilted.
7. **The graph with feedback was never tested on completion.** That was AppWorld's job. Learning from history through usage links was tested offline and added a little (+0.057 in the top 5).
8. **Everything ran locally**: local models (8 to 14B parameters) on one 12 GB GPU. A stronger model might finish more tasks and change the completion picture. The graph was built by `gemma4:12b`; a larger local model built a worse one, and API models were not tried.
9. **AppWorld problems were found and fixed before any result was used**: answers too large for the model, a scoring step our bridge skipped (every task scored as failed), and a crash on parallel calls. Runs before each fix were discarded. With all fixes in, a check that replays AppWorld's own reference calls through our setup passes 4 of 4 tasks, so the setup is right and the models are the limit.

So the claim we can make is: **on every test that could separate them, the graph did not beat what the registry already has, and the agent tests showed no gain**. We cannot claim the graph is proven useless for completion; no test we could run had the power to show a small gain. The Claude agent test (finding 27) could only have shown a large one, and it showed none.

## What to take from this

1. **Link skills to their tools in the registry's answer.** Show the top matching skill's tools next to the memory's tools. This was the best setup on MCP-Atlas.
2. **Use server context to pick servers.** A server's purpose and domain found the right server clearly better. This needs a fresh test before it ships.
3. **Fix the memory's recall limit.** Recall searches by vector in the database instead of loading the latest 500.
4. **Shrink the registry's search answer.** It attaches every tool that shares any word with the query, with full schemas. On the real servers one answer reached 157,000 characters, more than a local model can read. Cap the tools listed per server, or leave out their schemas.

## The registry's memory, and whether it scales

**What it does.** Every `search_registry` call is stored per user (the query, the use case and their vectors). Every 15 minutes a learning pass reads the gateway's audit log and links each search to the tool calls that followed in the same chain (gaps under 15 seconds, up to 5 searches). A search is then marked succeeded (a call returned successfully) or unused. On the next search, the registry loads the user's latest 500 learned searches, finds similar ones by vector and keyword, and puts up to 8 tools that worked before at the top of the answer. Skills get linked to the tools people called after reading them. An optional shared memory offers a use case to everyone once 3 or more users share it. Records expire after 90 days.

Note that "succeeded" means the tool call worked, not that the user's task was done; failed calls are not learned.

**What already scales.** Memory is per user and indexed by user and time. A search checks at most 500 records whatever the number of users, in milliseconds. Learning is incremental: each pass reads only the audit events since a user's oldest unlearned search.

**What does not yet.**

- **The 500-search limit.** A busy agent passes it in days, and then memory forgets the rest. Raising it makes each search slower in proportion.
- **One learning loop per registry copy.** With several copies running, each runs the pass. Tested since (brain eval finding 69): personal memory comes out the same, but two share passes at once duplicate shared use cases and count searches twice. An earlier version of this page said this "should be wasted work rather than wrong data"; for shared memory that was wrong.
- **New users get nothing.** Personal memory only helps someone who has done the task before. Shared memory is off by default and untested with many users.
- **Load, tested since (finding 69).** At the default 500-search limit, recall time stays flat from 0 to 20,000 stored searches per user and with 500,000 stored in all; memory adds about 0.1 s per search on one PC. Team access holds for personal and shared memory. But deleting a user's history does not remove them from shared memory, and one share pass takes at most 500 searches every 15 minutes.

## Next tests we would run

### A completion test small models can pass

AppWorld's tasks need 10 to 60 calls in the right order, which is beyond the local models: they measure the model, not the search. A fair completion test for search needs tasks a model can finish once it has the right tool:

1. **Tasks:** about 60 short tasks of 2 to 5 calls on one or two apps (for example, paying a contact back needs the contact lookup, the amount and the payment tool). Written from the apps' API documentation before any run, never from test results.
2. **Where search matters:** the apps sit among the 525 real servers, and some tasks need a tool whose name does not match the request's words.
3. **Scoring:** the app's real end state after the run (the payment exists, the note was saved), checked by a script per task. A right call with the wrong result fails.
4. **History:** a second set of tasks doing the same jobs with different details, run first so memory and feedback can learn; then frozen.
5. **Run:** the four setups (tool-level search, with memory, graph without and with feedback), 3 repeats each, the setups taking turns.
6. **Pilot first:** 20 tasks with tool-level search. Go on only if completion is between 20% and 80%, so there is room to see a difference either way.
7. **Measures:** completion, time, searches, tool calls and tokens per task.

### An enterprise memory, and how to test it

**Design.**

- **Three layers.** Personal memory (what this user did), team memory (what their group did, from the identity provider's groups) and organisation memory (jobs many teams repeat). A search draws on all three, personal first.
- **Access first.** A remembered tool is shown only if this user may use its server, checked at search time, not learn time.
- **No limit on recall.** Store search vectors in the database's vector index and query it, instead of loading the latest records.
- **Privacy.** Team and organisation layers keep the use case and the tools, never a user's raw query or identity, and need a minimum number of users before an entry is shared.
- **Learn better outcomes.** Record failed calls as well as successful ones, and let a task's end ("the payment went through") count more than a call returning without error. Weigh recent use more, and drop entries for tools that were removed or changed.
- **One learning job.** Run the learning pass once across registry copies (a database lock or a separate worker).

**Tests.**

1. **Scale:** simulated companies of 100, 1,000 and 10,000 users with up to a million stored searches. Measure search time (median and slowest 5%), learning pass time and storage, for the current recall and for vector-index recall.
2. **Quality:** split users into teams with overlapping jobs. Some users build history; then new users in the same team search. Does team memory help a newcomer find the right tools, and later finish the short tasks above, against personal memory only?
3. **Safety:** check that a user is never shown a tool they cannot access, that no raw query or name crosses users, and that nothing is shared below the minimum number of users.
4. **Several copies:** two registry copies on one database. The learning pass must run once and give the same memory as a single copy.

## Where things are

| What | Where |
|---|---|
| Every finding, with numbers and tests | [findings-log.md](findings-log.md) |
| The plan, with each test fixed before it ran | [plan.md](plan.md) |
| Graph builder, graph search, gateway service, AppWorld harness | `scripts/graph/` |
| Agent test run records (44 enterprise tasks) | `evaluations/knowledge-graph-search/runs/` |
| AppWorld data and logs | Not in the repository: AppWorld's licence asks that any redistribution be encrypted, so only task ids and totals are recorded here. |

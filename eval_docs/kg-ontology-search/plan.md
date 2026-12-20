# Ontology search: plan

*Started 2026-12-12, rewritten the same day after the data research. Branch `feat/kg-ontology-search`, cut from `feat/brain-phase2-personal-memory` at `85717f06`, in the worktree `.claude/worktrees/kg-search`.*

## The idea

Build a knowledge graph from everything the registry holds (servers, tools, skills), with an ontology a local LLM extracts from their registry text. Agents get two entry points instead of `search_registry`:

- `search_graph`: find the tools and skills for a use case by walking the graph.
- `provide_feedback`: tell the graph whether a search solved the user's problem.

The graph improves from that feedback, and is compared against tool-level search, with and without memory.

## What the experiment has to answer

1. **Does the graph pick the right copy of a system?** Finding 65: at 5,000 tools, agents call the wrong copy (a regional instance, a sandbox, a legacy archive) and nothing we tried fixed it. A graph can say outright that a server is one instance of a system, with a scope.
2. **Does it find tools and skills better on real data?** Our corpora are built for the eval. Real MCP servers and real-looking skills are messier.
3. **Does feedback make it better over time,** and more than the memory we already have?

No public dataset answers all three, so each question gets the data that fits it.

| Question | Data | How it is tested |
|---|---|---|
| 1. Right copy | Our enterprise and long-flow corpora at 5,000 look-alike tools | Search-quality gate, then agent runs |
| 2. Real data | MCP-Atlas servers and tasks, real padding from verified-mcp-tools, skills we write from past use | Retrieval only, no agent |
| 3. Feedback | Both: learning-curve rounds in the agent runs, and replayed past use on MCP-Atlas | Round 3 on hidden tasks; test half after replay |

Question 1 stays on our corpora because real registries do not have it in this form: their duplicates are different vendors' servers for the same service, not one organisation's instances with scopes.

## Where things live

Plans live in the repository on the branch they belong to, and each branch has its own worktree, so switching branches never hides a plan.

| What | Branch | Worktree | File |
|---|---|---|---|
| This plan and its findings | `feat/kg-ontology-search` | `.claude/worktrees/kg-search` | `eval_docs/kg-ontology-search/` |
| The three pull requests | `feat/brain-phase2-personal-memory` (pushed to the fork) | `.claude/worktrees/brain-eval` | `eval_docs/knowledge-graph-search/branch-split-plan.md` |
| Merge plan, findings 1 to 67 | same | same | `eval_docs/knowledge-graph-search/merge-requests-plan.md`, `findings-log.md` |
| The pull request branches, when built | one each, from the original repository's `main` | one worktree each | their plans stay in the eval worktree |

The eval worktree stays on its branch for good: it is the record the run pages link to. This branch's copy of `eval_docs/knowledge-graph-search/` is as of `85717f06`; the eval worktree's copy is the one to update.

## The real-data set (question 2)

### Sources

- **Tasks and their servers:** `ScaleAI/MCP-Atlas` on Hugging Face (CC BY 4.0, 15.6 MB Parquet). 500 tasks over 36 real servers; each needs 3 to 6 tool calls across servers by the paper (the gold paths in the file hold 3 to 17 calls, median 5; 106 of the 220 enabled tools appear in them), the prompt never names a tool, and the gold calls are in `TRAJECTORY`. The tool descriptions and schemas are not in the Parquet: they come from the server template in its GitHub repository (MIT). The card says 220 tools and the repository 307; count them ourselves.
- **Padding and real look-alikes:** `AgenticResourceDiscovery/verified-mcp-tools` (CC BY 4.0, 45.9 MB JSONL). 31,411 tools with descriptions and JSON schemas from 2,223 live servers, read around August 2026, duplicates kept.
- **Downloaded 2026-12-14** to `.scratchpad/graph/data/` (never committed), pinned: MCP-Atlas at revision `8c563b55`, Parquet SHA-256 `2d7bc052...58d0`; verified-mcp-tools at revision `8356c907`, `tools.jsonl` SHA-256 `b98e7aa2...3ece`, `servers.jsonl` `338bb372...6f1f`. MCP-Atlas names its tools but holds no descriptions. Its GitHub server template (MIT, downloaded at commit `a0b3c979`) pins each of the 36 servers' packages but holds no descriptions either; verified-mcp-tools describes only 5 of the 220 tools by server and name, since it covers hosted servers and MCP-Atlas mostly uses local ones; Glama's catalog needs a key and visible attribution. Two ways remain, both open: read each pinned package's source for its tool descriptions, without running it; or run each server in an isolated container only to list its tools, which executes third-party packages and needs a decision first. The verified-mcp-tools part of the registry is built (`scripts/graph/real_registry.py`: 24 same-service look-alikes, such as GitHub, Google Maps, weather, PubMed and Wikipedia servers, plus 461 seeded fill servers; 485 servers, 4,791 tools) and extracted ahead, since the cache works per server.
- **Skill style and capability list:** Anthropic's `knowledge-work-plugins` (Apache 2.0): 254 real enterprise skills shipped with the MCP servers they use. Not loaded; used as the model for how our skills are written and for the list of capabilities (CRM, project tracker, data warehouse, HRIS and so on).

### The registry

At 5,000 tools, to match the other runs, with a fixed seed:

1. Every MCP-Atlas server and tool.
2. Every verified-mcp-tools server offering the same service as an MCP-Atlas server (another GitHub, Slack or maps server), found by name and checked by hand. These are the real look-alikes.
3. Random verified-mcp-tools servers up to 5,000 tools.

Later, all 31,411 tools. Everything is served by the existing fake servers, so nothing calls a real service. The registry file is frozen and its SHA-256 recorded.

### History and test

The 500 tasks are split at random, with a fixed seed, into two halves:

- **History (250):** what users did before. It may be read to write skills and replayed as feedback.
- **Test (250):** never read by anyone or anything before scoring: not while writing skills, not by the graph builder, not by the feedback replay.

### Skills, written from past use

People write skills for jobs they do often, so skills, tools and tasks should be correlated. We write them:

1. **From history:** group the history tasks by the job they do (their prompts and the tool chains they used) and write one skill per job that recurs.
2. **From the tools alone:** a smaller set for jobs no history task shows, written from the server and tool definitions, as a plugin author would.
3. **In the real style:** like the knowledge-work plugins, most skills name a capability (`~~crm`), some name a server, few name exact tools. Include near-copies of some skills, and a few that need a capability the registry lacks.
4. **By Claude, not the local model** that builds the graph, so the builder is not reading its own phrasing back. The prompt used is saved beside the skills, and the skill set is frozen and hashed.

A test task that does a job seen in history then has a matching skill, without the skill having been written from its wording. A test task with a new job has none, as in real use.

**Gold skills,** fixed before any search runs: a skill is relevant to a test task when its tool steps cover at least half of the task's gold tools and at least two of them. A script applies the rule; a sample of 30 tasks is checked by hand. Report how many test tasks have a matching skill.

### Queries

A test task needs several tools, so one search with the whole prompt is not how an agent works. Each test prompt is split once into sub-queries by the local model, the split is cached and frozen, and every setup gets the same queries. Results are reported for the whole prompt and for the sub-queries.

## Design

### Platform

Neo4j Community Edition 5.26 in Docker, behind a compose profile, for the experiment. Cypher makes paths such as action, system, instance, tool easy to write; its vector index lets a search start from the nearest concepts; its browser shows what the model built. The graph sits behind a small store interface, so a MongoDB version or Relate by Neo4j (embedded, Apache 2.0) can replace it if the experiment wins and upstream will not take a new server. Community Edition is GPLv3, which needs a decision before anything goes upstream.

The extraction is our own, with a fixed ontology, not a text-to-graph builder: our input is already structured, and a fixed ontology gives graphs that are comparable between builds, cacheable and checkable against a schema.

### Input

A snapshot of the registry taken through its API: every server with its description and tags, every tool with its description and input schema, every skill with its description, body and tools. The snapshot is a JSON file with a SHA-256, recorded in each run page.

**Leakage rule:** the builder reads only the snapshot. It never reads task files, goals, phrasings, lookups or MCP-Atlas test tasks. Skills written from MCP-Atlas history are part of the snapshot on purpose: they stand for skills users wrote from past work.

### Ontology

Nodes:

- `Domain`: finance, HR, IT and so on.
- `Capability`: a kind of system, such as CRM, project tracker or data warehouse.
- `System`: a product, such as a general ledger or GitHub. It `PROVIDES` capabilities.
- `Server`: a registered MCP server, `INSTANCE_OF` a `System`, with a `scope` (main, a region, a business unit, sandbox, legacy archive) and whether it is the main instance.
- `Tool`: `ON` a `Server`, with its effect (reads or writes) and its own vector.
- `Action`: what a tool does, as a verb and object ("refund payment"), with a vector. A tool `PERFORMS` actions. These are SING's "intentions": 3 or 4 per tool.
- `Entity`: the business object an action works on ("invoice", "ticket"), with a vector. An action `ACTS_ON` an entity.
- `Skill`: with its description and its own vector. It `NEEDS` capabilities, `USES` the tools it names (each edge carrying its step number) and `PERFORMS` the actions its body describes, so a skill and a tool that do the same job meet at the same `Action`.

Skill to skill, after Graph of Skills:

- `REQUIRES`: one skill needs what another produces.
- `ALTERNATIVE_TO`: near-copies that do the same job.

A tool or capability a skill names but the registry lacks stays as a dangling reference with a count, never a guessed link.

Learned from feedback:

- `UseCase`: a use-case sentence's vector, clustered. `SOLVED_BY` a tool or a skill, with success and failure counts.
- `NEXT`: tool to tool within a use case, with counts, for multi-step jobs.

### Building it

1. Take the snapshot.
2. **Per server,** one call to the local model through Ollama with all its tools: actions (written SING's way, from a few example requests per tool first), entities, effect, system, capabilities and scope. The reply is constrained to a JSON schema, checked against it and retried when it fails. Temperature 0. Cached by the SHA-256 of the server's text.
3. **Per skill,** after the servers: its actions, capabilities, inputs and outputs, and the tools it names, matched to tools in the graph by name and then by vector. Cached the same way. `REQUIRES` and `ALTERNATIVE_TO` come from a second pass over skill pairs that are close in vector space.
4. Merge synonyms: embed the action, entity and capability labels, merge pairs above a threshold, and ask the model about borderline pairs.
5. Group servers into systems and instances by name and description.
6. Load into Neo4j with `MERGE`, with vector indexes on actions, entities, tools, skills and use cases.
7. Record the graph's hash, the model, the prompt version and node and edge counts.

Before any search, review 50 tools and 20 skills by hand against what the model extracted.

### Choosing the builder model: a bake-off

SING built its graph with an API model (DeepSeek-V3.2), and small local models often break schema-bound JSON. Building is offline, like indexing, so the local-only rule for agents under test does not bind it. Price barely separates the candidates (a few dollars at 5,000 tools), so pick on quality:

- **Candidates:** Claude Haiku 5.5 (Batch API), DeepSeek V4 Flash, Qwen3.5-35B through a hosting provider (top of the Structured Output Benchmark, arXiv 2604.25359), and the local `gemma4:12b`, plus the larger local `qwen3:14b` and `qwen3.6:35b` (the last does not fit in 12 GB of video memory and runs partly on the CPU, so slowly).
- **Test set:** the same 50 tools and 20 skills as the hand review, the same prompt and schema for every model, temperature 0.
- **Scores:** on the core corpus, where the truth is known: effect accuracy against each tool's read-only flag, and skill-to-true-tool recall@5 by action vectors, next to the raw-text baseline (78%; `gemma4:12b` scored 82%, finding 4). Then share of replies that pass the schema on the first try and after retries; on the hand review, share of actions, capabilities, systems and scopes judged right; cost and time per 50 tools. Graded without knowing which model wrote which reply.
- **Pick:** the best hand-review score among models whose JSON passes at least 95% after retries; on a tie, the cheaper. Prices are checked on each provider's own page first, and keys go in `.env`.
- **Fairness:** whatever text the winner writes (actions, capabilities) is also added to tool-level search's documents, so a graph win comes from the structure, not from better descriptions.
- **Local side check:** if an API model wins, the local model also builds the 5,000-tool graph and runs the gate, because an organisation may not be allowed to send its registry to an API.

### `search_graph`

Parameters: `query`, `use_case`, `max_results`, and optionally `previous_search_id` with `previous_solved`, the feedback shortcut.

1. Embed the query and the use case; find the nearest actions, entities, tools, skills and learned use cases.
2. Walk to tools: action to tools, entity to actions to tools, use case to what solved it, skill to the tools of the systems that provide what it needs.
3. Score each tool and skill on description match, action match and graph evidence (trying Personalized PageRank, as SING does), plus learned counts. Prefer a system's main instance unless the query names a scope.
4. Return tools grouped by system, each with its instance's scope and the other instances that exist. A matching skill comes back as a bundle: the skill, the skills it `REQUIRES`, and its steps resolved to tools on the main instance. Of `ALTERNATIVE_TO` skills only the best is shown, with a count of the others. Plus a `search_id`.

### Feedback

- **Implicit, the main signal.** The memory code already links each search to the tool calls that follow it through the gateway. The graph reuses that to update `SOLVED_BY` and `NEXT` counts.
- **Explicit.** `provide_feedback(search_id, solved, note)`, or the same through `previous_search_id` and `previous_solved` on the next search.
- **Replay.** For MCP-Atlas, each history task is run through the same code path as a search followed by its gold tool calls, so both learning setups receive the same past use without an agent. This is perfect feedback: a real agent picks wrong tools, gives up, or never searches the way the gold path implies. So the replay shows the most feedback could do, and only the agent runs show what it does with real, noisy feedback.
- **Rules.** Feedback changes only counts and learned use cases, never the extracted ontology. It is kept per user, keyed on the account's immutable id. Learning shared between users waits until this works for one user.

### Changes to the code

- `docker-compose`: a `neo4j` service behind the `graph` profile, password from `.env` (done).
- Settings: `GRAPH_SEARCH_ENABLED`, `NEO4J_URI`, `NEO4J_USER`, `NEO4J_PASSWORD`.
- `registry/graph/`: the store interface, the Neo4j store, search and feedback; routes `POST /api/graph/search` and `POST /api/graph/feedback`.
- `scripts/graph/`: the snapshot, the builder and its cache, the MCP-Atlas loader, the split, the replay.
- Gateway: tools `search_graph` and `provide_feedback`, and a setting for which search tool the gateway shows, so an agent always sees exactly one.
- Eval harness: a setup that uses `search_graph`.

## Eval plan

Four setups, all on the same code base:

1. Tool-level search.
2. Tool-level search with memory.
3. Graph search without feedback.
4. Graph search with feedback.

**Gate, no agent.** A script sends fixed queries straight to each search and compares what comes back with the known right answers; no model picks tools or calls them. It is fast (minutes, not a day of GPU), repeatable to the byte, and isolates search from the agent's mistakes, but it cannot say whether agents finish tasks. Graph search must at least match tool-level search on both before any agent runs:

- Our corpora at 5,000 look-alike tools: top-1, NDCG@10, and how often a look-alike copy ranks above the right tool in the top 3. Skill lookups in the same corpora.
- MCP-Atlas test half: tool and server Recall@5 and MRR (comparable with SING), full recall of each task's gold tools at 10, skill Recall@5 on tasks with a matching skill, and how often a skill is returned for a task that has none. Scored strictly on the gold tools, and leniently with a look-alike server's equivalent tool counted, both reported; the strict score decides.

**Feedback without an agent.** On the MCP-Atlas test half, setups 2 and 4 after the history replay against setups 1 and 3: does past use help on new tasks?

**Agent runs.** Our enterprise tasks at 5,000 look-alike tools (44) and long-flow tasks at 5,000 tools (72), with learning-curve rounds and the hidden split for the two learning setups. Three runs per setup, setups interleaved, `gemma4:12b`, batch 512, at most 60 steps. MCP-Atlas agent runs need API keys for 16 of its servers; its 20 keyless servers could be added later through its Docker sandbox.

**Measures.** Completion, calls to the wrong instance, steps, tokens, searches per task, and for the learning setups the round-3 result on hidden tasks.

**Primary comparisons, fixed now:**

1. Graph search against tool-level search: wrong-instance calls and completion at 5,000 tools (question 1).
2. Graph search against tool-level search: full recall at 10 on the MCP-Atlas test half, strict (question 2).
3. Graph search with feedback against tool-level search with memory: round-3 completion on hidden tasks (question 3).

**Statistics.** `compare_runs` with the paired bootstrap and the sign-flip test, Holm correction across the three comparisons, the number of tasks that differ, and the false-alarm check on replicate runs. A difference counts only when the bootstrap and the sign-flip test agree after Holm.

## Steps

0. Branch, worktree and plan. Done 2026-12-12.
1. Neo4j service, store interface, loader and snapshot. Done 2026-12-14 for the corpus snapshot: the in-memory and Neo4j stores pass the same tests against a live Neo4j; a snapshot through the registry API waits for the stack. Data for step 4 is downloaded, pinned to its Hugging Face revision, under `.scratchpad/graph/data/`.
2. Ontology builder and cache; the model bake-off on 50 tools and 20 skills (well under $1); build our 5,000-tool corpus with the winner and record its hash. The local side is done 2026-12-14: `scripts/graph/build_ontology.py` (Ollama, thinking off, prompt version 2), `load_graph.py` and `merge_labels.py`. On the core corpus `gemma4:12b` gave 50 of 50 valid replies on the first try in 131 seconds; the graph (hash `2595b3d6`) holds 187 tools, 322 actions, 61 entities, 70 capabilities, 27 systems and 22 skills, and is loaded in Neo4j. The bake-off's API candidates wait for keys.
3. `search_graph` and the gate on our corpora. On the current code, since nothing upstream changed in search. If the gate fails here, stop and look before building more.
4. Real data: download MCP-Atlas and verified-mcp-tools, build the 5,000-tool registry, split history and test, write the skills, fix the gold skills, split the test queries. Freeze and hash all of it.
5. Build the real-data graph; the gate on the MCP-Atlas test half.
6. Feedback, implicit and explicit, and the history replay.
7. Merge the original repository's `main` (73 commits; nine files changed on both sides), rebuild the stack, run the tests and one short eval run, so every agent run shares one base.
8. Agent runs, each result written up in `findings-log.md` here as it comes in.
9. Decide, including what the three pull requests should hold, and if the graph wins, how it could go upstream.

## The pull requests wait for this

Decided 2026-12-12: the pull requests in `branch-split-plan.md` are not built until this experiment has a result, because it may change what is worth merging. If graph search with feedback beats tool-level search with memory, it could replace the memory pull request; if graph search beats tool-level search outright, the case for the tool-level search pull request changes. Tool-level search stays the baseline either way, and the graph keeps a vector per tool, so that work carries over.

## Risks

- A small local model may extract a poor ontology. The hand review and the gate catch that before agent runs.
- Our corpora state scope in plain words, which a model picks up easily; a win on question 1 is an upper bound.
- Real look-alikes may be just as good as the gold tool, so the strict MCP-Atlas score undercounts; that is why the lenient score is reported beside it.
- We write the skills, and we run the experiment. The test half stays unread, gold skills come from a fixed rule, and the authoring prompt is saved, so the bias can be checked.
- MCP-Atlas tasks are single prompts and are not run end to end here, so question 2 says how well search finds things, not whether agents finish.
- Agents may rarely call `provide_feedback`; implicit feedback comes first.
- Feedback can be gamed. Counts only, kept per user, no shared learning in this experiment.
- GPU time: the builds take hours on the RTX 4070 and the agent runs a day or more. Runs wait while the GPU is in use for anything else.

## Never committed

`.env`, the Neo4j password, Neo4j's data volume, `.oauth-tokens/`, `extra_env/`, uv.lock churn, `vectors.json`, and the downloaded datasets (fetched by script and checked by hash instead).

## Background (research, 2026-12-12)

### Graph stores and builders looked at

- **Neo4j LLM Graph Builder:** turns documents into a graph with labels the model invents. Ollama support marked as in development; users report schema extraction failing with Ollama models. Not used.
- **`neo4j-graphrag` (`SimpleKGPipeline`):** a fixed schema of node types, relationship types and patterns, with pruning. Its schema format is a model for ours.
- **Relate by Neo4j:** new embedded graph database, Cypher, vector indexes, Apache 2.0, a Neo4j Labs project. Upstream candidate; too new for the experiment.
- **Graphiti:** temporal graph for agent memory, an LLM call on every write, pre-1.0. Its idea of invalidating old edges instead of overwriting them is worth borrowing.
- **LightRAG, Microsoft GraphRAG, Cognee:** retrieval over documents or agent memory, not tool selection.
- **FalkorDB GraphRAG-SDK:** drafts ontologies, but its docs say Ollama models are for answering only.
- **MongoDB's LangChain graph store:** `$graphLookup` over documents; keeps the registry on one database.
- **Kuzu:** archived in October 2025.
- **Neo4j Context Engine:** paid enterprise product, private preview. Not needed.

### SING (arXiv 2606.16591)

A graph of servers, tools and intentions over 779 real MCP servers and 7,471 tools from a Glama snapshot. An LLM writes example requests per tool, then 3 or 4 verb and object intentions, merged across servers; generated multi-step chains link tools that are used together. At query time the agent splits the task and calls Discover per subtask; tools are scored on description, intention and Personalized PageRank, all weights 1. On the full corpus, server Recall@5 over MCP-Zero rose from 0.79 to 0.90 (MCP-Bench), 0.43 to 0.54 (MCP-Universe) and 0.20 to 0.32 (MCP-Atlas); MCP-Universe success rose from 35.0 to 45.1. It does not learn from feedback, does not test look-alike copies, and released no code or data.

### Skill research

- **Graph of Skills (arXiv 2604.05333):** skill graph with dependency, workflow, semantic and alternative edges; reverse-aware Personalized PageRank pulls in prerequisites. On 1,000 skills, reward 34.4 against 27.4 for loading every skill and 21.5 for vector search, with fewer than half the input tokens. Libraries of 200 to 2,000 skills on Hugging Face, licence unchecked.
- **SkillSeek (arXiv 2609.38822):** at 34,000 skills, look-alike skills outrank the right one; BM25 Recall@5 falls from 0.55 to 0.39 as the pool grows.
- **SkillsBench:** 192 skills and 89 tasks with labelled skills (Apache 2.0). Its skills work on files and name no MCP tools, so it does not test what the graph adds; kept as an option for a skills-only check.
- No public dataset links skills to MCP tools.

### Plugin survey

| Repository | Plugins | With skills | With MCP servers | Both | Skills in those |
|---|---|---|---|---|---|
| `anthropics/knowledge-work-plugins` | 22 | 22 | 21 | 21 | 254 |
| `anthropics/claude-plugins-official` | 57 | 21 | 15 | 5 | 25 |

Of the 256 knowledge-work SKILL.md files, 3 name exact MCP tool ids, 55 name a capability placeholder such as `~~project tracker` or `~~crm` (the plugin's `CONNECTORS.md` says any server in that category works), about 198 mention a known server by name (rough word match) and 27 mention none. Real skills are written against a kind of system, which is why the ontology has `Capability`. Community marketplaces (about 834 plugins in 43 marketplaces, per `chat2anyllm/awesome-claude-plugins`) were not surveyed.

### Other MCP datasets

MCP-Zero (308 servers, 2,797 tools, April 2025, no JSON schemas); MCPToolBench++ (1,509 tasks, 87 tools, records similar tools across servers, licence unstated); MCP-Bench (28 servers, synthesized tasks, needs API keys); MCP-Universe (206 tasks); LiveMCPBench (70 servers, 527 tools).

## The MCP-Atlas test, fixed before scoring (2026-12-17)

After findings 8 to 10, this tests SING's own setting: real multi-step requests on a real registry, with links learned from past use.

**Data.**
- Registry: the 5,011-tool real registry (525 servers: the 36 MCP-Atlas servers, real look-alikes, real filler), extraction prompt version 4.
- Tasks: MCP-Atlas split by `scripts/graph/atlas_tasks.py` (seed 20261217) into 250 history and 250 test tasks, file SHA-256 `71a3f79a...`. Gold tools: the distinct tools each reference trajectory calls (2 to 8, median 4).
- Queries: the user's request as written, and its steps. `scripts/graph/split_steps.py` has `gemma4:12b` split each request into 1 to 8 plain-language steps from the request alone (no tool, server or skill names). Both searches get the same steps.
- Skills: 26 written by Claude from the history half only (prompts and tool sequences), as real SKILL.md files in `scripts/graph/atlas_skills/` (a "Use when..." description, `allowed-tools`, steps, pitfalls). Before any scoring, phrases echoing the 30 test requests seen in the hand check were taken out; tool lists did not change. A skill is gold for a task when at least two of the task's gold tools are among its tools, or one when it has two tools or fewer; a 30-task hand check follows.

**Searches.** Both embed with `all-MiniLM-L6-v2`.
1. Tool-level search: the registry's search, run live, no memory.
2. Graph search, SING's method with what findings 8 to 10 taught:
   - per step: tool text + server context (as in finding 7), no per-tool actions;
   - skills: a skill's score (its text against the step) is added to the tools it lists;
   - usage links from the history half: tools called in the same task, and one after the other, weighted by count. Personalized PageRank (restart 0.15, 30 iterations) from the step's top 10 tools, weighted by score; its result, scaled to a maximum of 1, is added at weight 0.5.
   - Variants for diagnosis only: without usage links, without skills, with per-tool actions.
- Queries longer than 512 characters (the registry's limit; 8 test requests) are cut to 512 for both searches.
- Each step returns 10 tools; the steps' lists are merged round-robin, without repeats, to one ranked list.

**Primary measure.** Full recall at 10 on the 250 test tasks: whether every gold tool is in the merged top 10 (strict: the MCP-Atlas tool itself, not a look-alike). Graph search against tool-level search, paired bootstrap and sign-flip; clear only if both agree.

**Secondary.** Mean tool recall at 5 and at 10; the same on the whole request as one query; server recall at 5; skill recall at 5 on tasks with a gold skill.

**Not in this test.** Tool-level search with memory replayed on the history half (setup 2) runs only if graph search wins, since graph search uses the history and tool-level search does not.

**Tool-level search with memory, replayed (added before scoring it, 2026-12-17).** The registry's memory does not reorder results; it adds a `worked_before` list beside them. `scripts/graph/atlas_memory.py` replays it offline with the registry's own functions (`registry/brain/memory.py`) and live settings (up to 8 tools, use-case score at least 0.3, query score at least 0.5, one observation):
- Each history task becomes past searches that succeeded with the tools its reference trajectory called, in order: one per step (query vector = the step) with the request as its use case.
- Each test task asks with its request as the use case (primary), or per step by query vector alone (secondary).
- What the agent sees, `worked_before` tools first and then the tool-level results, without repeats, cut to 10, is scored like the other runs and paired against graph search.

**Live test, fixed before it runs (2026-12-17).** The offline replays are repeated live: the real registry loaded, the 26 skills registered, and a fresh caller (`eval-caller-13`, no past records) whose memory is learned by the registry itself from real `search_registry` calls (one per step, with the request as use case) followed by the history tasks' tool calls through the gateway to fake servers, with the registry's default chain timings. Test tasks then call `search_registry` per step and the request as one query, with no tool calls. Scored like finding 11 on what an agent sees, per search cut to 10 and merged across steps round-robin: the search's tools; `worked_before` then the search's tools; and `worked_before`, then the top skill's `allowed-tools`, then the search's tools (`scripts/graph/atlas_live.py`). Results are reported for all 250 tasks and for the two groups of finding 13 (closest history overlap below 0.8, and 0.8 or more).

Live setup notes, before any test search: the 26 skills are registered from a skills-only branch of the fork (`eval/mcp-atlas-skills`); read back through the registry's API they match graph search's skill file exactly, so graph search's run already uses the registry's skills. The 22 skills and 36 servers of the earlier eval are switched off for the test; the gateway's own server (`/airegistry-tools`) stays on, as `search_registry` needs it, so searches see 526 servers.

## Next steps after finding 14 (planned 2026-12-17, before any run)

Findings 11 to 14 measured only whether the right tools were shown, on skills written from the history tasks. The steps below check that gain with realistic skills, test the full ontology fairly, and then measure what matters: whether agents finish tasks.

### Rules for every step

- Local only: no API keys, no live services, local models for agents.
- Success is the task's real end state, checked by the benchmark's own tests. Calling the right tools, or with valid arguments, is not success.
- Agent runs report completion, time per task, searches per task, tool calls and tokens.
- Skills are written from tool or API documentation only, never from tasks, and frozen before the first run.
- Paired bootstrap (10,000) and sign-flip (20,000), seed 20261217; clear only when both agree and, for agent runs, beyond the run-to-run noise of about 0.02 to 0.03.
- Each step's test is fixed in this file before it runs; each result becomes a finding.

### Steps

Every search compared by agents runs behind the gateway, under the same tool name, description and result count as `search_registry`, and embeds with the registry's model (`all-MiniLM-L6-v2`, finding 9). Graph search learns its usage links from the gateway's audit log of the history runs, the same source memory learns from.

1. **Memory cap (done, finding 15).** The registry's 500-record cap explains the whole gap between live and replayed memory, so every later run sets the cap above its history's size before it starts.
2. **Main-instance rule (code).** Build the ontology's "prefer the main instance unless the query names a scope" step, which finding 10's look-alike losses point to.
3. **Graph search behind the gateway, with feedback (code).** A search tool with the same name, response shape and result count as `search_registry`, for the pruned graph (server context and skills) and the full graph (server, system, capability, domain, scope with the main-instance rule, skills; no per-tool actions, which hurt in findings 8 to 10 and 12). Feedback as designed above (Feedback), switchable off to give graph search without feedback:
   - **Implicit, the main signal:** each graph search gets a `search_id`; the gateway's audit log links it to the tool calls that follow, with the same chain rule as memory (`registry/brain/learning.py`), and updates `SOLVED_BY` (use case to tool or skill, with success and failure counts) and `NEXT` (tool to tool) counts.
   - **Explicit:** `provide_feedback(search_id, solved, note)`, and `previous_search_id` with `previous_solved` on the next search.
   - **Rules:** feedback changes only counts and learned use cases, never the extracted ontology; it is kept per caller; benchmark scores are never fed back, since a real deployment has no test to say what worked.
4. **Right copy, and harness check (a day).** The earlier eval's 44 enterprise tasks at 5,000 look-alike tools, through the gateway: tool-level search, pruned graph and full graph, without feedback. Measures: calls to the wrong instance (question 1; a call to a sandbox or regional copy is a real failure whatever the completion stand-in says) and harness faults. The full graph goes on to AppWorld if it clearly cuts wrong-instance calls against the pruned graph; otherwise the pruned graph, which is simpler. AppWorld has one copy of each app, so it cannot test this.
5. **AppWorld setup (needs approval to download).** Check its licence (including the encrypted bundles), size, offline use and Docker support first; install in Docker. Its 9 apps (457 APIs) are served by its MCP server and registered among the 525 real servers. Skills from its API docs by a local model, frozen before any run; they also stand in for realistic skills. Its data is never posted: no task text, API output or agent log in any commit, only task ids and totals. Our own gateway agent does the tasks; AppWorld's agents read all API docs up front and never search, so they cannot test search.
6. **AppWorld pilot (half a day).** 20 dev tasks with tool-level search. Checks that changes made through its MCP server are what its tests score. If `gemma4:12b` completes under 10%, try `ministral-3:8b`; if no local model reaches 10%, stop and report. The pilot's time per task fixes the repeats (2 or 3), written here before step 9.
7. **Explicit feedback check (half a day).** On dev tasks, after a short history: the chosen graph with feedback, with and without the explicit tool offered to the agent. Explicit feedback stays only if it raises completion without clearly more time or calls, since agents may report it badly or not at all.
8. **AppWorld history.** Train tasks run through the gateway, once per learning setup, each with its own caller; memory and graph feedback both learn from their run's audit log. During the test both are frozen, so repeats stay independent and start from the same learned state.
9. **AppWorld test (about 3 days).** `test_normal` with the design's four setups: tool-level search; tool-level search with memory; graph search without feedback; graph search with feedback. Scored by AppWorld's own end-state tests. Primary comparisons, fixed now: graph search with feedback against tool-level search with memory (does feedback beat the memory we have), and graph search without feedback against tool-level search (does the graph itself help agents finish).
10. **Decide.**
    - The graph is kept only if graph search with feedback beats tool-level search with memory on completion without clearly more time or searches.
    - If the graph without feedback beats tool-level search but feedback adds nothing over memory, the useful part (skills linked to their tools, server context, the main-instance rule) goes into the registry's search, and learning stays in memory.
    - Otherwise the graph is dropped.
11. **Write up and restore.** Findings, a short summary for the merge request, the registry returned to its state before each step.

Measures for agent runs: completion (primary); completion without collateral damage; completion on tasks using two or more apps; time, searches, tool calls and tokens per task; search response size; and why each failed task failed (the right tool never shown, shown but not called, or called and the task still failed).

Dropped: realistic skills on MCP-Atlas, since AppWorld's skills come from documentation only and its test measures completion.

tau2-bench stays in reserve (a model plays the user, and few tools per domain). MCP-Universe is out (live services and keys).

### Status (2026-12-18)

Steps 1 to 6 ran. Step 6 stopped the AppWorld branch by its own rule: no local model completed a dev task (finding 18). Steps 7 to 9 were not run, so the graph with feedback was never tested on completion. Step 10 was decided on the evidence of findings 8 to 18 after a fairness review of every test (finding 19): the graph is not adopted. The plain-language write-up is [summary.md](summary.md). Restoring the registry (step 11) waits for the owner's go-ahead.

## Cold-start links test, fixed before generating or scoring (2026-12-19)

**Question**: can links between tools, inferred from the registry export alone with no task history, help search on MCP-Atlas? Every useful link in findings 11 to 14 came from the 250 history tasks: the usage links, and the 26 skills written from those tasks. This test removes the history.

**Input**: `snapshot-real.json` only (525 servers, 5,011 tools: names, descriptions, tags, parameter names). The generator never reads tasks, steps, gold tools, history skills or earlier runs.

**Generation** (`scripts/graph/coldstart_skills.py`): for each server with two or more tools, `gemma4:12b` at temperature 0 writes up to 3 skills: a name, a "Use when..." description, and the server's tools the job uses, in order. A skill keeps only tool names that exist on that server and is dropped if fewer than 2 remain. No skill spans servers: the export says nothing about which servers are used together, and guessing that from names would be fitting to the benchmark's servers. Every server is treated the same, whether it is an MCP-Atlas, look-alike or filler server.

**Links**: built from the generated skills with the same rule as the usage links: tools in one skill linked both ways, and each tool linked forward to the next one in the skill's order.

**Arms** (graph search as in finding 11, `all-MiniLM-L6-v2`, the 250 test tasks, per step and whole request):

1. Graph search with text and server context only: no skills, no links. The cold baseline, never measured before.
2. Arm 1 plus the generated skills.
3. Arm 1 plus the generated links.
4. Arm 1 plus both.

**Measures**: as in the MCP-Atlas test. Primary: needed tools in the top 10, per-step search. Paired with a bootstrap interval and a sign-flip test; a difference counts only when both agree.

**Comparisons, in order**: arm 4 against tool-level search (`run-pr1-on.json`, 2026-12-18); arm 4 against arm 1; arms 2 and 3 against arm 1. Reported beside, not tested: graph search with history (finding 11), memory (findings 11 and 14). Also reported by finding 13's overlap groups, which are now fixed: below 0.8 (new) and 0.8 or more (repeated).

**Expected**: a small gain over arm 1 at best. Per-server skills cannot link tools across servers, and most MCP-Atlas tasks span servers.

## Memory combined with graph search, fixed before running or scoring (2026-12-19)

**Question**: does graph search add anything on top of the registry's memory? Memory wins on repeated tasks (0.642 against 0.392) and graph search on new ones (0.495 against 0.436), but no run has combined them. Finding 14's "memory plus top skill" used skills only, not graph spreading.

**Methods**, taken from common practice for joining an exact-recall memory with graph retrieval:

- memory first, then a second search behind it: the registry's own `worked_before` layout, which acts as a gate, since memory lists tools only when a past search scores above its threshold;
- reciprocal rank fusion (RRF) of the two ranked lists, the usual parameter-free way to merge rankings whose scores are not comparable;
- spreading from memory's hits: memory's tools become extra seeds of the graph's personalized PageRank, as in graph memories that run PageRank from their first hits.

**Arms** (MCP-Atlas, the 250 test tasks, `all-MiniLM-L6-v2`, memory replayed offline as in finding 11 with every history record and the registry's live settings; graph search as in finding 11 with its 26 history skills and usage links):

1. Memory over graph search: `worked_before` tools first, then graph search's results, no repeats, cut to 10 (`atlas_memory.py --tool-level run-graph.json`).
2. RRF of memory's list and graph search's list, k = 60, cut to 10.
3. Arm 1, but graph search also restarts its PageRank at memory's tools: each remembered tool is a seed with the weight of that query's best text seed.

No setting is tuned on the test tasks: k = 60 is the usual default, and every other value is finding 11's.

**Measures**: as in the MCP-Atlas test. Primary: needed tools in the top 10, per-step search. Paired with a bootstrap interval and a sign-flip test; a difference counts only when both agree. Reported for all tasks and for finding 13's overlap groups: below 0.8 (new, 154 tasks) and 0.8 or more (repeated, 96).

**Comparisons, in order**: arm 1 against memory alone (`run-tool-level-memory.json`); arm 2 against arm 1; arm 3 against arm 1.

**Fairness**: graph search's skills were written from the history tasks, and memory learns from the same history, so both sides use the same information.

**Expected**: arm 1 beats memory alone on new tasks, since graph search fills the places after memory's tools better than tool-level search, and ties on repeated tasks, where memory's tools come first either way.

### Added before running arm 3: no hand-written skills, and memory per user (2026-12-19)

Two gaps in arms 1 to 3. The 26 skills were written from the history tasks, so they list exactly the tools real jobs used; a team will not have skills that clean, which makes arm 1 a best case. And memory holds every history search under one caller, so it behaves as one memory shared by everyone, while the registry's memory is personal.

**Users**: MCP-Atlas has none, so every task, history and test, gets one of 10 made-up users by a fixed rule: the SHA-256 of its task id, as a number, modulo 10. A test task searches as its user, and personal memory recalls only that user's history searches. The graph's usage links still come from every user's history, as a shared graph would.

**Arms** (graph search without skills is finding 12's run, `run-graph-no-skills.json`: server context and usage links only):

4. Shared memory over graph search without skills.
5. Personal memory over tool-level search.
6. Personal memory over graph search without skills.

**Comparisons, in order**: arm 4 against shared memory alone (does the graph help without hand-written skills?); arm 6 against arm 5 (does a shared graph help personal memory?). Reported beside, not tested: arm 6 against shared memory alone. Measures and groups as above.

**Expected**: personal memory well below shared memory, since each user sees about a tenth of the history; the shared graph's gain larger there than over shared memory.

## Agent test on MCP-Atlas: memory with graph search against memory with tool-level search (drafted 2026-12-19, fixed before any agent run)

**Question**: does putting graph search behind the memory raise how many MCP-Atlas tasks an agent completes? Finding 21 measured search only: with realistic skills, graph search behind shared memory found more needed tools (+0.034, on new tasks only). Finding 16's agent test could not separate setups, because agents completed 5 to 8% of tasks with every one. This test is sized from a pilot so it can detect a difference, and it stops early if the local model cannot do the tasks.

**Tools without API keys or live services**: each test task's recorded trajectory holds every tool output (1,206 outputs over the 250 test tasks, none empty), and MCP-Atlas's claims are written from those outputs. The agent's tool calls are answered from them:

- a call to an MCP-Atlas tool that the task's trajectory used gets the recorded output whose arguments share the most key-value pairs with the call's (ties: the earliest not yet returned);
- any other call (another MCP-Atlas tool, a look-alike or a filler tool) gets the fixed reply "No results for this request."

So nothing runs third-party server code and nothing leaves the machine. The cost is realism: wrong arguments to the right tool still get the recorded answer, and a look-alike tool that would really work returns nothing. Both arms get the same rules. The rules reward finding the right tool, which is what search changes.

**Agent**: a local model through Ollama with two tools, `search_tools(query)`, which returns the arm's top 10 tools with their server, description and input schema, and `call_tool(tool, arguments)`. One fixed system prompt for every arm, written before the pilot and never changed for results. At most 30 steps. The task's request is passed to memory as the use case, as in finding 11. Memory and usage links are built once from the 250 history tasks; nothing is learned during the test. Memory is shared (one caller); personal memory is not covered.

**Arms**:

- A, the ceiling, pilot only: no search; the task's own 10 to 25 enabled tools are handed over, as MCP-Atlas runs it.
- B: shared memory over tool-level search (the registry with tool-level search on, MCP-Atlas loaded with its look-alike and filler servers, as in finding 71's re-test).
- C: shared memory over graph search without skills (arm 4 of finding 21).

**Scoring**, MCP-Atlas's own rule: each claim is judged fulfilled (1), partly fulfilled (0.5) or not fulfilled (0); a task's coverage is the mean; it passes at coverage 0.75 or more. The judge is a local model other than the agent's, at temperature 0, one call per claim, using MCP-Atlas's judge prompt if its licence allows reuse, otherwise our own with the same three labels. The judge never sees which arm wrote an answer.

**Pilot** (50 test tasks, the first 50 by SHA-256 of the task id; one run per task per arm; its runs are not used in the main comparison):

1. Model: arm A with `gemma4:12b` and with `qwen3:14b`; the main test uses whichever passes more pilot tasks. This choice uses only the ceiling arm, so it cannot favour B or C.
2. Judge check: 40 pilot answers are judged by hand, blind to arm, and compared with the local judge. If pass or fail agrees on fewer than 34 of 40, the other local model is tried as judge; if neither reaches 34, the main measure becomes "every needed tool called" and coverage is reported only.
3. Stop rule: if arm A passes fewer than 10 of the 50 pilot tasks with the chosen model, the main test is not run; the finding reports the pilot and says the local models are too weak to show a difference.
4. Size: from B and C's pilot runs, the share of tasks where they disagree and the time per run give the number of runs per task (1 to 3) needed to detect a 5-point pass-rate difference with 80% power over the 250 tasks. If 3 runs per task cannot reach it, the estimate, the expected GPU time and the choice to run anyway go to the user before the main test.

**Main test**: arms B and C on all 250 test tasks, the number of runs per task from the pilot, arms interleaved task by task.

**Measures**: primary, the pass rate, averaged over a task's runs and paired by task. Secondary: coverage; every needed tool called; searches used; tool calls; wall time; the prompt tokens the agent read (context used). Paired bootstrap interval and sign-flip test; a difference counts only when both agree. Also reported by finding 13's groups, new and repeated.

**Decision**: graph search becomes a pull request (links in MongoDB, run inside the registry, no Neo4j) only if C passes more tasks than B with both tests agreeing, and searches used and time per task are not clearly higher for C. Otherwise finding 19's decision stands.

**Expected**: a small gain for C on new tasks at most, since its search gain was +0.034 and an agent can recover from a weaker search by searching again.

## Agent test 2 on MCP-Atlas: a tool-search prompt, checked on the pilot tasks, scored on the 200 others (fixed 2026-12-19, before any run)

**Why**: in the pilot (finding 22) the agent with search passed 1 of 50 tasks, against 22 with the tools handed over. Its failures: it said it had no access to the user's data without searching; it searched for facts ("James Joyce birth date") instead of tools, repeating one query up to the step limit; and it called only 33 of the 84 needed tools that its searches showed. All of these concern how the agent uses search, which the first prompt did not explain.

**Change**: one new system prompt for the two search arms, written from those failure kinds without naming any MCP-Atlas tool, server or task, and frozen here:

> You complete the user's request by using tools. The tools can reach the user's own files, databases, repositories and accounts as well as public data, so never say you lack access before you have searched for a tool. You do not know the tools in advance. search_tools finds tools, not answers: describe the kind of action a tool should perform, what it does and on what, not the fact you want. Each result gives a tool id; to use a tool, call call_tool with that exact id and its arguments. Prefer calling a tool you have already found over searching again, and never repeat a search you have already made. Requests often need several tools in turn: use each result to decide the next step. Base your answer on the tool results. When you have everything, reply with the final answer as plain text, without calling a tool.

Everything else is as in the first agent test: `gemma4:12b` (chosen in the pilot), temperature 0, at most 30 steps, replayed tool outputs, the same two search arms (shared memory over tool-level search; shared memory over graph search without skills), the same judge (`qwen3:14b`, checked 40 of 40 by hand) and MCP-Atlas's pass rule.

**Tasks**: the prompt was written after reading the 50 pilot tasks' failures, so those tasks are used only for the gate below. The comparison uses the other 200 test tasks, which no prompt was written from.

**Gate** (on the 50 pilot tasks, both search arms with the new prompt, one run each): the held-out test runs only if either arm passes at least 10 of the 50. Otherwise it stops, and the finding reports the gate. The prompt is not changed after the gate in either case.

**Held-out test**: both arms on the 200 other test tasks, one run each (temperature 0 makes repeats identical), arms interleaved task by task. The share of tasks where the arms disagree in the gate gives a power estimate, reported with the result; the test runs whatever it says, since it costs a few hours.

**Measures**: two main measures, each paired by task with a bootstrap interval and a sign-flip test, a difference counting only when both agree: the pass rate, and the prompt tokens the agent read per task (context used; the pilot's lead from finding 22). Secondary: coverage, every needed tool called, searches, seconds, hitting the step limit; by finding 13's groups, new and repeated.

**Decision**: as in the first agent test, graph search becomes a pull request only if it passes more tasks with both tests agreeing, without clearly more searches or time. A context saving alone is reported but does not decide it.

## Agent test 3: live keyless tools from MCP-Atlas's own sandbox (fixed 2026-12-19, before any agent run on live tools)

**Why**: findings 22 to 24 showed that replayed outputs answer only the original run's exact tools and arguments, so completion with search measured luck, not search. This test runs real tools.

**Tools**: MCP-Atlas's sandbox image (`ghcr.io/scaleapi/mcp-atlas:1.2.8`) on this machine, bound to localhost, with no API keys. Its keyless servers run, plus MongoDB with MCP-Atlas's own sample data restored into a separate local MongoDB (a connection string, no key). Two changes were needed to make the image start its Python servers, and they change no tool: each `uvx` server gets `--with mcp<2`, because the image now resolves `mcp` 2.x, which those servers cannot import; nothing else in the server set changes. DuckDuckGo search runs but its site blocks the sandbox as a bot; that is left as it is (no workaround for bot detection), and the Met Museum's search API now answers HTTP 410. Tools of servers that do not run (keyed servers, `weather`, and the look-alike and filler servers in the registry) answer "This tool is unavailable for this request. Use a different tool." A tool that answered so is refused until a later search returns it again (suggested by the user after finding 24). Errors from running tools are passed to the agent as they come. The sandbox's own result cache is on, so equal calls get equal results across arms.

**Tasks**: the test tasks whose every needed tool runs live, whose every recorded call succeeded when replayed live on 2026-12-19, and that do not need DuckDuckGo: 43 tasks, 36 of them outside the 50 pilot tasks (`live-tasks-final.json`). All 43 are used; the 7 pilot tasks were read while writing the prompt, which affects both search arms alike. The 36 are reported separately.

**Agent**: `qwen3.6:35b`, chosen before any live run because in finding 24's exploration it followed the instruction to switch tools while `gemma4:12b` did not. Temperature 0, seed 0, at most 30 steps. The prompt for the search arms is agent test 2's prompt plus one sentence, explored in finding 24: "A tool that replies that it is unavailable cannot be used for this request: choose a different tool from your search results, or search for another kind of tool." The handed arm keeps its prompt.

**Arms**: the task's tools handed over (the ceiling); shared memory over tool-level search (registry, PR 1); shared memory over graph search without skills. Arms interleaved task by task, one run each.

**Scoring**: MCP-Atlas's rule with the same judge (`qwen3:14b`, checked 40 of 40 by hand). Live data may differ from when the claims were written; that affects all arms alike. Main measures, paired by task, bootstrap and sign-flip test, a difference counting only when both agree: pass rate, and prompt tokens read. Secondary: coverage, every needed tool called, searches, seconds, step limit, refused and unavailable calls. With 43 tasks only a large difference can show; the sizing is reported with the result.

**Decision**: as in the first agent test.

## Agent test 4: Claude subagents on live keyless tools (fixed 2026-12-20, before any subagent run)

**Why**: agent tests 1 to 3 used small local models, and the registry's real users are agents like Claude. Finding 25's agent results describe a 35B local agent only. This test puts a Claude-class agent on the same tools, searches and tasks, with no API key: Claude Code subagents, started from the eval session, on the user's plan.

**Agent**: a Claude Code subagent with the model alias `sonnet`, one fresh subagent per run, started with no context from the eval session (not a fork). It works in its own temporary git worktree, which holds none of the git-ignored eval data. It reaches tools only through `scripts/graph/atlas_agent_cli.py` (search, list tools, call a tool, submit the answer), which talks to a local service, `scripts/graph/atlas_claude_service.py`. The service holds the three setups and records every search, call and answer. Each run's id is opened by the orchestrator with a key the subagent does not have, so it cannot pick its task or setup. No temperature or seed can be set, so reruns vary more than in test 3.

**Instructions** (the same for every run apart from the setup's lines): the user's request as MCP-Atlas gives it; how to use the command; the search setups get agent test 3's search prompt word for word, after one sentence saying that search_tools, call_tool and replying with the answer mean the search, call and answer commands, and the handed setup gets its prompt after two sentences on listing and calling its tools and on the answer command; at most 30 searches and calls (the service enforces it and then asks for the answer); the final answer is submitted with the answer command. The rules: use only that command, do not read, list or search files on the machine, do not search or browse the web, and run no other program. Nothing names an MCP-Atlas tool, server or task.

**Tools, searches and tasks**: exactly as in agent test 3: the same sandbox, the same unavailable and refused replies, the same shared memory, tool-level search through the registry, and graph search without skills, and the same 43 tasks.

**Pilot, then held-out**: first the 7 pilot tasks in all three setups (21 runs), one run at a time, setups in test 3's order. The pilot passes if every run submits its answer through the command and no run breaks a rule. The orchestrator reads each subagent's transcript for any tool use other than the command; a run that breaks a rule is dropped and reported. If the pilot passes and the user agrees to the plan usage, the 36 held-out tasks follow (108 runs) with nothing changed.

**Scoring**: the same judge (`qwen3:14b`), claims and pass rule as test 3. Main measure: pass rate, paired by task, bootstrap and sign-flip test, a difference counting only when both agree. Secondary: coverage, every needed tool called, searches, steps, seconds, step limit, refused and unavailable calls, and the subagent's total tokens as Claude Code reports them. Prompt tokens are not comparable with test 3's and are not a main measure here. The pilot's 7 tasks are reported on their own and never pooled with the held-out result.

**Decision**: as in the first agent test. A result here says what a Claude-class agent completes on live keyless MCP-Atlas tools; it does not change finding 19's search results, which need no agent.

### Added after a void first attempt, before any tool call (2026-12-20)

The subagents' temporary worktrees are built from `main`, which does not have the command, so the first pilot run could not reach any tool and made no call. It is void and its task is run again. From then on the command is a copy of `scripts/graph/atlas_agent_cli.py` in its own folder outside the repository, and the instructions give its full path. Nothing else changes. A smoke test before any subagent run also found that Git Bash on Windows rewrites a tool id starting with a slash into a Windows path; the command now undoes that.

### Changed after the pilot, before any held-out run (2026-12-20)

The pilot failed its gate because five runs filtered the command's output with shell tools (finding 26). The user decided that an agent may do this: a real agent working through a long result would. The rule becomes: information comes only through the command, and standard command line tools may filter or work through its output. Reading, listing or searching other files on this machine, and any web access, are still breaks.

- The instructions' first rule now reads: "Reach information only through that command. You may use standard command line tools, such as grep, head or a short script, to filter or work through the command's output when it is long. Do not otherwise read, list or search files on this machine, and do not search or browse the web. The tools reached through the command are your only source of information." Nothing else in the instructions changes.
- The transcript check flags any tool other than Bash, any web access, any file listing, any path other than the command's folder or the run's own saved output, and any Bash command that does not run the command. Each flag is read by hand.
- Under this rule all 21 pilot runs pass the check; one flag was a path passed as an argument to a sandbox tool, which is not this machine.
- Held-out rows are recorded with model `sonnet-subagent-v2` so they cannot mix with the pilot.
- Runs may go several at a time, each on a different task, as in most of the pilot.
- Everything else in the plan stands: 36 held-out tasks in all three setups (108 runs), same judge, pass rule and measures, a difference counting only when the bootstrap and sign-flip test agree.

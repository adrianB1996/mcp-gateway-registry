# Ontology graph search: findings log

Findings from the experiment in [plan.md](plan.md), in the order they came in. Numbering starts at 1; the brain eval's findings 1 to 67 live on `feat/brain-phase2-personal-memory`.

## 1. The local builder can think itself out of an answer (2026-12-14)

With Ollama's default, `gemma4:12b` reasons before it answers. On the core corpus that worked for 27 of 28 servers, all on the first try, but for one server (`/dealflow`, 8 tools) it spent the whole token budget reasoning (12,546 characters, `done_reason: length`) and returned an empty reply, three times, since temperature 0 makes each retry the same. The builder now sends `think: false` (prompt version 2), logs any reply cut at the token limit, and the cache keys on the prompt version, so no reply from the old setting is reused.

## 2. Embedding merges join opposite verbs (2026-12-14)

Merging action labels by `nomic-embed-text` similarity at 0.92 joined "request code reviews" with "provide code reviews" and "tick off close checklist" with "get close checklist": in short phrases the shared object outweighs the verb. The genuine merges in the same run all kept their verb ("open an incident" and "open incident", "merge pull requests" and "merge pull request"). Actions now merge only when their first word matches; other close pairs are reported for review, not merged. Entities and capabilities have no verb and keep the plain threshold.

## 3. MCP-Atlas tool descriptions have to be recovered (2026-12-14)

MCP-Atlas lists its 220 tools by name only; its server template pins packages and holds no descriptions either. verified-mcp-tools describes 5 of them by server and name; Glama's catalog needs a key and attribution. `scripts/graph/atlas_tool_sources.py` downloads each pinned package as an archive, never runs it, and reads each description next to the tool's name: 166 of 220 found. Of the 54 missing, 25 are on four servers the template does not list (AniList, F1, Rijksmuseum, balldontlie) and 11 are Notion's, generated from an OpenAPI file at run time. Missing tools enter the registry with an empty description, the same text for every search setup.

## 4. The local extraction is good enough to go on with (2026-12-14)

Checked against what the core corpus knows and the builder never saw:

- **Effect:** 187 of 187 tools were marked reads or writes correctly.
- **Domain:** right for every server, but with different words for the same area ("hr" and "human resources", "legal" and "legal compliance"). Domains are not merged yet.
- **Skill to tool, by exact label:** of the 65 pairs of a skill and a tool it really uses, 3 share an action label (5%) and 21 share a capability label (32%). The model words the same work differently from each side ("post adjustments" in a skill, "post adjusting entry" on the tool), so search cannot rely on exact labels.
- **Skill to tool, by vector:** ranking the 127 named domain tools for each skill by the closest pair of extracted actions puts 82% of the true tools in the top 5 and 95% in the top 10 (median rank 2). The same ranking on raw text, the skill's description and body against each tool's description, gives 78% and 86% (median rank 3). The extracted actions do a little better than raw text; with 65 pairs the gap is not yet a result.

Which issues come from the model's size: none of findings 1 to 3 (a setting, the embedding step and missing data). The uneven wording between skills and tools is partly the model and mostly the method, since each server and skill is extracted alone with free text; giving the model the labels already in use, or a pass that maps new labels onto them, should help more than a larger model. The bake-off now has an objective score for this: skill-to-true-tool recall@5 on the core corpus, next to effect accuracy and the raw-text baseline above.

## 5. The 5,011-tool extraction, and a larger local model does no better (2026-12-14)

`gemma4:12b` extracted the real registry (525 servers, 5,011 tools) in 52 minutes: 517 servers, every MCP-Atlas and look-alike server among them, all on the first try. The 8 failures are all random fill servers. In 6 the model changed tool names (`get_longevity` written as `longevity`), one was still too long for a 16K context, and one has dozens of Spanish tool names it dropped. Listing each server's exact tool names as an enum in the reply schema should end the renaming.

`qwen3:14b`, the larger model already installed, on the same core corpus with the same prompt (`scripts/graph/score_extraction.py`):

| Model | Servers ok | Effect accuracy | Skill-to-tool recall@5 | recall@10 | Time |
|---|---|---|---|---|---|
| `gemma4:12b` | 28 of 28 | 187 of 187 | 82% (65 pairs) | 95% | 131 s |
| `qwen3:14b` | 26 of 28 | 169 of 171 | 76% (58 pairs) | 93% | 609 s |

The larger local model is slower, fails more and scores lower, so `gemma4:12b` stays the local builder. The API models in the bake-off are still untested.

## 6. A constrained schema only helps if the prompt shows the choices (2026-12-16)

Prompt version 3 gave the reply schema each server's tool names as an enum, and domains a fixed list of 22. On the core corpus every one of the 28 servers came back as domain "other": constrained decoding forces a value from the list, but the model never sees the list, so it chose the one value that is always safe. Tool names did not have this problem, since they are already in the prompt. Version 4 writes the domain list into the instructions; the core corpus then got one domain per corpus area (both HR servers "human resources", both legal servers "legal and compliance"), with every other score unchanged: 50 of 50 replies on the first try, 187 of 187 effects, skill-to-tool recall@5 82% (recall@10 94%, one pair lower than version 2). The 5,011-tool registry rebuilt with version 4 in 57 minutes: 523 of 525 servers, all on the first try, against 517 with version 2. Of the two left, one still drops a tool whose name contains a dot (`signals.resume`) and one is too long for a 16K context.

## 7. First gate run on the core corpus: graph search side only (2026-12-16)

`scripts/graph/run_gate.py` runs the brain-eval lookups through graph search (`scripts/graph/graph_search.py`: a tool scores on its text, its closest extracted action and its server's context; every weight fixed at 1 before the run) and writes the same report format as `run_retrieval.py`. Extraction: `gemma4:12b`, prompt version 4, labels merged.

| Category | Queries | NDCG@10 | MRR | Hit@1 |
|---|---|---|---|---|
| tool-name | 117 | 0.981 | 0.974 | 0.957 |
| server-purpose | 36 | 0.990 | 0.986 | 0.972 |
| tool-capability | 36 | 0.911 | 0.900 | 0.833 |
| near-duplicate | 30 | 0.957 | 0.944 | 0.900 |
| skill | 33 | 0.991 | 1.000 | 1.000 |

Collision ladder hit@1: 1.00 at level 1, 0.875 at 5, 0.75 at 10.

For orientation only: tool-level search on an earlier version of the same 187-tool corpus (run `2026-12-03-corpus-v2-arm-b`, same query counts) scored NDCG 0.953, 0.889, 0.899, 0.895 and 0.977 in the same order, and 0.95, 0.85, 0.80 on the ladder. That is not a comparison: the corpus version differs, the registry embeds with its own model, and nothing is paired. Graph search looks higher on server purpose and near-duplicates and lower on the collision ladder at level 10. The paired comparison needs tool-level search run live on this corpus, then `compare_runs.py`.

## 8. The gate on the core corpus: graph search does not beat tool-level search, and its gains come from the embedding model (2026-12-17)

Tool-level search ran live on the same corpus (SHA-256 `304bdacc...`, all 28 servers checked field by field against the registry), retrieval only, run `2026-12-17-gate-core-tool-level` in the brain-eval runs folder. The brain was on, but it only adds fields to a search response and does not change the ranking. Paired against graph search (finding 7) on 252 lookups:

| Category | n | Tool-level NDCG | Graph NDCG | Difference (95% interval) | Sign-flip p, Holm |
|---|---|---|---|---|---|
| all | 252 | 0.960 | 0.971 | +0.011 (-0.007 to +0.029) | 0.25 |
| server-purpose | 36 | 0.892 | 0.990 | +0.098 (+0.036 to +0.160) | 0.050 |
| near-duplicate | 30 | 0.891 | 0.957 | +0.066 (-0.002 to +0.156) | 0.33 |
| skill | 33 | 0.977 | 0.991 | +0.015 (-0.015 to +0.048) | 0.50 |
| tool-capability | 36 | 0.954 | 0.911 | -0.043 (-0.099 to +0.010) | 0.33 |
| tool-name | 117 | 0.996 | 0.981 | -0.015 (-0.030 to -0.003) | 0.26 |

Collision ladder hit@1 at level 10: tool-level 0.85, graph 0.75. The gate is not passed: overall there is no clear difference, and the one category that improves (server purpose) is only borderline once both tests are required.

Diagnosis, run afterwards on the same lookups by switching the score's parts off (so these numbers explain the result and are not a result):

| Variant | near-dup | server-purpose | skill | tool-capability | tool-name | ladder at 10 |
|---|---|---|---|---|---|---|
| tool-level search (MiniLM) | 0.891 | 0.892 | 0.977 | 0.954 | 0.996 | 0.85 |
| text only (nomic, no graph) | 0.955 | 0.980 | 0.991 | 0.971 | 0.992 | 0.08 |
| text and actions | 0.914 | 0.990 | 0.991 | 0.905 | 0.977 | 0.08 |
| text and server context | 0.970 | 0.976 | 0.991 | 0.934 | 0.991 | 0.78 |
| full graph search | 0.957 | 0.990 | 0.991 | 0.911 | 0.981 | 0.75 |

Three things follow. The gains in server purpose and near-duplicates come from embedding each tool's own text with `nomic-embed-text` instead of the registry's `all-MiniLM-L6-v2`; no graph is needed for them. The extracted actions make tool ranking worse: they are short paraphrases ("cancel invoice", "get invoice") that match sibling tools of the right server as well as the right one, so the right server is found and the wrong tool in it comes first. Server context is what separates look-alike copies (ladder 0.08 to 0.78), but tool-level search already does that a little better.

The core corpus has well-written descriptions and single-tool lookups, which is the setting where SING's gains were smallest. Whether a graph helps on terse real descriptions and multi-step tasks (MCP-Atlas) is still open; any new scoring must be fixed before it sees those tasks.

## 9. Like for like on the core corpus: with the registry's embedding model, graph search ties tool-level search overall and finds servers better (2026-12-17)

Finding 8 compared graph search embedded with `nomic-embed-text` against tool-level search embedded with `all-MiniLM-L6-v2`, so the embedding model was a second difference (recorded as finding 68 in the tool search log). Graph search was rerun with `all-MiniLM-L6-v2`, copied out of the registry image, with everything else unchanged and fixed before the run. Paired on the same 252 lookups (NDCG@10; sign-flip p with Holm across the five categories):

| Category | n | Tool-level | Graph (MiniLM) | Difference (95% interval) | Sign-flip p, Holm |
|---|---|---|---|---|---|
| all | 252 | 0.960 | 0.961 | +0.001 (-0.015 to +0.017) | 0.87 |
| server-purpose | 36 | 0.892 | 0.972 | +0.080 (+0.027 to +0.140) | 0.042 |
| near-duplicate | 30 | 0.891 | 0.919 | +0.028 (+0.004 to +0.064) | 0.26 |
| skill | 33 | 0.977 | 0.974 | -0.003 (-0.054 to +0.045) | 1.00 |
| tool-capability | 36 | 0.954 | 0.923 | -0.031 (-0.088 to +0.022) | 0.74 |
| tool-name | 117 | 0.996 | 0.977 | -0.019 (-0.036 to -0.003) | 0.26 |

Collision ladder hit@1 at level 10: tool-level 0.85, graph 0.80. Server purpose is the one clear result (both tests agree, and on hit@1 too, Holm 0.042). The rest is a tie. Switching the score's parts off with MiniLM tells the same story as with nomic: text alone finds servers well (0.972) but cannot separate look-alike copies (ladder 0.08); server context brings the ladder to 0.85; the extracted actions lower tool-capability (0.943 to 0.911 when added to text alone).

So on a small corpus with well-written descriptions the graph adds server finding and nothing else. The open question is scale, where tool-level search loses the right copy among look-alikes; the 5,000-tool gate on the same lookups is running.

## 10. The gate at 5,000 tools with look-alike copies: graph search is worse overall, better only at finding servers (2026-12-17)

Corpus: the enterprise corpus padded to 5,006 tools on 642 servers with look-alike copies (`build_corpus.py --lookalike 5000`, SHA-256 `4ecececb...`, the same as the 5,000-tool runs of 2026-12-11). Extraction: `gemma4:12b`, prompt version 4, 642 of 642 servers and 30 of 30 skills on the first try, 46 minutes. Embedding model for both searches: `all-MiniLM-L6-v2`. Skills ranked: the 22 registered in the registry. Tool-level search: run `2026-12-17-gate-lookalike-5000-tool-level` in the brain-eval runs folder.

A first tool-level run was discarded: loading the corpus registered three of the eval's fake servers (`audiencelab`, `context7`, `microsoft-learn`) again, the registry's security scan flagged them, and they stayed switched off, so 27 of 283 lookups had an answer tool-level search could not return. The kept run switched them back on after the load (a local-only override, as in the earlier runs) and checked they were still on after the search.

| Category | n | Tool-level | Graph | Difference (95% interval) | Sign-flip p, Holm |
|---|---|---|---|---|---|
| all | 283 | 0.886 | 0.847 | -0.039 (-0.072 to -0.006) | 0.020 |
| server-purpose | 36 | 0.680 | 0.900 | +0.221 (+0.108 to +0.336) | 0.001 |
| near-duplicate | 30 | 0.858 | 0.900 | +0.043 (-0.020 to +0.106) | 0.41 |
| skill | 33 | 0.977 | 0.974 | -0.003 (-0.054 to +0.045) | 1.00 |
| tool-capability | 36 | 0.829 | 0.740 | -0.088 (-0.185 to +0.002) | 0.23 |
| tool-name | 148 | 0.937 | 0.821 | -0.115 (-0.157 to -0.075) | <0.001 |

Collision ladder hit@1: tool-level 0.75 at level 1 and 0.73 from level 5 on; graph 0.83, 0.77, 0.71, 0.65 and 0.56 at levels 1, 5, 10, 25 and 50.

Graph search is clearly worse overall on NDCG (both tests agree), clearly better at finding the right server (+0.22), and clearly worse on bare tool names (-0.12). The gate fails at scale too.

Why, from switching the score's parts off on the same lookups (NDCG):

| Variant | near-dup | server-purpose | tool-capability | tool-name | ladder at 1 / 10 |
|---|---|---|---|---|---|
| tool-level search | 0.858 | 0.680 | 0.829 | 0.937 | 0.75 / 0.73 |
| text only | 0.798 | 0.886 | 0.820 | 0.800 | 0.40 / 0.31 |
| text and actions | 0.802 | 0.880 | 0.670 | 0.755 | 0.37 / 0.21 |
| text and server context | 0.866 | 0.912 | 0.853 | 0.858 | 0.87 / 0.75 |
| full graph search | 0.900 | 0.900 | 0.740 | 0.821 | 0.83 / 0.71 |

- **Bare tool names**: 40 of graph search's 46 tool-name losses put a look-alike copy of the right tool first (`ledgerline-subsidiary/post_adjustment` above `ledgerline/post_adjustment`). A bare name says nothing about which copy is meant; tool-level search ranks the main instance first, graph search has no rule for that. The plan's "prefer the main instance" step was not built.
- **The extracted actions hurt again**: added to text alone they lower tool-capability from 0.820 to 0.670 and tool names from 0.800 to 0.755; added to text and server context they lower tool-capability from 0.853 to 0.740 and tool names from 0.858 to 0.821. They help near-duplicates (0.866 to 0.900).
- **Server context is the useful part**: with no extracted actions at all, it beats tool-level search on server purpose (0.912 against 0.680) and tool-capability, and ties on look-alike copies.

So the part of the graph that earns its place is the server layer (a server's text, system, capabilities and domain), used to pick the server; the per-tool actions do not. Any next design (server context plus a main-instance rule, without per-tool actions) must be tested on queries it has not seen: these lookups have now been used for diagnosis twice.

## 11. SING's setting on MCP-Atlas: graph search beats tool-level search alone, but loses to tool-level search with the registry's memory (2026-12-17)

**Setup** (fixed in the plan before scoring): 250 real MCP-Atlas test requests on the 5,011-tool real registry, every search on `all-MiniLM-L6-v2`. Each request is split into plain-language steps by `gemma4:12b` from the request alone. Both searches learn only from the 250 history tasks: graph search through usage links and 26 SKILL.md skills; tool-level search through the registry's `worked_before` memory, replayed offline with its own code and live settings. Scores count only the MCP-Atlas tool itself, never a look-alike.

| Per-step search, test tasks | Tool-level search | Tool-level search with memory | Graph search |
|---|---|---|---|
| Needed tools in the top 5 | 0.115 | **0.429** | 0.339 |
| Needed tools in the top 10 | 0.146 | **0.515** | 0.455 |
| All needed tools in the top 10 | 0.012 | **0.188** | 0.092 |
| Right servers in the top 5 | 0.161 | 0.461 | 0.463 |

- **Against tool-level search alone, graph search is clearly better** on every measure (top 10: +0.309, 95% interval +0.275 to +0.344, sign-flip p < 0.001; 178 tasks better, 4 worse).
- **Against tool-level search with memory, graph search is clearly worse** on tools (top 5: -0.090, interval -0.135 to -0.046, p < 0.001; all needed tools in the top 10: -0.096, p < 0.001) and ties on servers.
- **Memory matched by each step's query vector, without a use case, does better still**: top 10 0.618, against graph search's 0.455 (p < 0.001).
- Graph search names a gold skill in its top 5 for 73% of the 215 tasks that have one; the registry has no MCP-Atlas skills loaded, so this has no tool-level counterpart yet.

So graph search's lead over tool-level search came from learning which tools this team used, and the registry's memory turns the same history into better results than PageRank over usage links does. The diagnostic graph variants (no usage links, no skills, with actions) follow in the next entry.

## 12. What graph search's MCP-Atlas result is made of: the skills carry it (2026-12-17)

Diagnostic variants of finding 11's graph search, on the same 250 test tasks, per-step search:

| Graph search variant | Needed tools in the top 5 | In the top 10 | All in the top 10 |
|---|---|---|---|
| As in finding 11 (server context, skills, usage links) | 0.339 | 0.455 | 0.092 |
| Without usage links | 0.282 | 0.408 | 0.084 |
| Without skills | 0.161 | 0.213 | 0.008 |
| With per-tool actions | 0.293 | 0.383 | 0.064 |
| Tool-level search, for reference | 0.115 | 0.146 | 0.012 |

- **Skills carry most of the gain.** Taking them out drops tools in the top 10 from 0.455 to 0.213 (p < 0.001, 144 tasks worse, 3 better). A skill that matches the step lends its score to the tools it lists, and that brings in tools whose own descriptions do not match the step.
- **Without skills, graph search is only a little better than tool-level search** (top 5 0.161 against 0.115, p < 0.001), and that includes the usage links.
- **Usage links add a little** (top 5 +0.057, p < 0.001).
- **Per-tool actions hurt again**, as in findings 8 to 10 (top 10 -0.073, p < 0.001).

So the useful idea is a skill's link to its tools, not the ontology graph. Both the skills and the usage links come from the history half, as the registry's memory does; the memory alone is still ahead (finding 11). The open question is whether a skill-to-tool boost adds to tool-level search with memory.

## 13. Memory's MCP-Atlas lead comes from repeated tasks; on new tasks graph search with skills is ahead (2026-12-17, split chosen after seeing results)

MCP-Atlas repeats itself: 56 of the 250 test tasks call exactly the tool set of some history task, and 96 overlap a history task by 0.8 or more (Jaccard on gold tools). Splitting finding 11 by each test task's closest history task (this split was not in the plan; it answers a question raised after the results):

| Closest history task's overlap | Tasks | Tool-level search | With memory | Graph search |
|---|---|---|---|---|
| Below 0.4 | 22 | 0.180 | 0.296 | 0.383 |
| 0.4 to 0.8 | 132 | 0.173 | 0.459 | 0.514 |
| 0.8 or more | 96 | 0.100 | 0.642 | 0.392 |

(needed tools in the top 10, per-step search)

- On repeated tasks (0.8 or more), memory is far ahead of graph search: -0.251 for graph search, 95% interval -0.326 to -0.176, p < 0.001.
- On the other 154, graph search is a little ahead: +0.059, interval +0.004 to +0.115, p 0.039. Both tests agree, but the split was chosen after the fact, so this is a lead to confirm, not a result.

So memory is strongest where a team repeats a task it has done before, and skills linked to their tools help most on tasks that are new. The live test (next) reports both groups, fixed in the plan before it runs.

## 14. Live through the gateway: the registry's memory plus its top skill beats graph search on new and repeated tasks (2026-12-17, groups fixed before the run)

The live test ran MCP-Atlas through the real gateway. The registry held the 525 real servers (5,011 tools), the gateway's own tool server and the 26 skills; the skills read back from the registry match graph search's skills exactly. A clean caller made the 250 history tasks (1,217 tool calls, all answered by fake servers), the registry learned from its audit log (1,019 of 1,081 searches matched to calls), then the 250 test tasks were searched with no calls. Tool-level search scores exactly as offline (recall at 5 0.115), so the setup matches.

Needed tools in the top 10, per-step search:

| Closest history task's overlap | Tasks | Tool-level search | With memory | Memory plus top skill | Graph search |
|---|---|---|---|---|---|
| All | 250 | 0.146 | 0.408 | 0.615 | 0.455 |
| Below 0.8 | 154 | 0.174 | 0.332 | 0.570 | 0.495 |
| 0.8 or more | 96 | 0.100 | 0.530 | 0.687 | 0.392 |

"Memory plus top skill" shows what an agent sees: the memory's tools, then the tools of the top skill the registry's skill search returns, then tool-level results.

- **Finding 13's lead holds, now fixed before the run.** On tasks below 0.8, graph search beats memory alone: +0.163, 95% interval +0.109 to +0.215, p < 0.001. On repeated tasks memory alone wins: -0.138 for graph search, p 0.002.
- **Memory plus the top skill beats graph search overall** (+0.160, interval +0.120 to +0.201, p < 0.001) and on both groups: +0.075 on tasks below 0.8 (p < 0.001) and +0.296 on repeated tasks (p < 0.001). Recall at 5 on tasks below 0.8 is not clearly different (+0.029, p 0.22).
- **Live memory is below the offline replay** (recall at 10 0.408 against 0.515). The registry recalls only a caller's latest 500 records (`brain_max_records`), and this caller holds 1,081, so the earlier half of history is never seen. The live chain rule also tags each search with the calls of its whole chain rather than its own step.

So the registry already has what graph search adds: skills linked to their tools. Showing the top skill's tools next to the memory's tools, without any ontology graph, does better than graph search on this test. The 500-record cap is worth a look for callers with long histories.

## 15. The registry's 500-record recall cap explains the whole gap between live and replayed memory (2026-12-17, fixed before the run)

The offline replay of finding 11 was rerun keeping only the latest 500 history records (`atlas_memory.py --max-records 500`), as the registry's `brain_max_records` default does. Needed tools in the top 10, per-step search, test tasks:

| Memory | Top 10 | Top 5 | All in top 10 |
|---|---|---|---|
| Replayed, all 1,081 records | 0.515 | 0.429 | 0.188 |
| Replayed, latest 500 | 0.405 | 0.339 | 0.104 |
| Live (finding 14) | 0.408 | 0.345 | 0.104 |

- **The cap costs 0.110 on the top 10** (95% interval -0.145 to -0.077, p < 0.001; 67 tasks worse, 15 better).
- **Capped replay and live memory agree task by task** (+0.003, p 0.55; 4 tasks differ each way). So the live chain rule, which tags a search with its whole chain's calls, costs nothing here; the cap is the whole gap.

So memory forgets everything but a caller's latest 500 searches, here under half of the 1,081 history searches. A busy agent reaches 500 searches in days. Every later run sets the cap above its history's size before it starts, and the cap is a candidate change for the registry: a higher default, or recall by vector search in the database instead of loading the latest records.

## 16. Behind the gateway at 5,000 look-alike tools, neither graph cuts calls to the wrong instance (2026-12-17, rule fixed before the run)

Step 4 of the next-steps plan. The 44 enterprise tasks ran on the look-alike corpus (5,006 tools on 642 servers, 310 of them look-alike copies of the record servers; sha256 `4ecececb...`), three runs per search, the searches taking turns run by run. Every search answered the gateway's own `search_registry` tool:

- **Tool-level search**: the registry's search at `/airegistry-tools`, three fresh callers with no history (the registry learns only when asked, as `BRAIN_LEARN_INTERVAL_SECONDS=0`).
- **Pruned graph**: a copy of the gateway's MCP server at `/airegistry-tools-graph`, whose registry address is `graph_service.py --mode pruned` (server text and skills, no system, capability or domain).
- **Full graph**: the same at `/airegistry-tools-graph-full`, `--mode full` (adds system, capability and domain, with the main-instance rule).

The graph answers follow the registry's result split (the limit spent on servers and skills with the 60% per-type cap, and max(3, ceil(0.6 x limit)) tools), so the agent gets the same counts from either search. Neither graph learns in this step.

Each task's mean over its three runs, against tool-level search (paired bootstrap and sign-flip, 44 tasks):

| Measure | Tool-level search | Pruned graph | Full graph |
|---|---|---|---|
| Runs calling a look-alike copy | 0.250 | 0.341 (+0.091, p 0.32) | 0.227 (-0.023, p 0.85) |
| Completed | 0.076 | 0.053 (p 0.69) | 0.053 (p 0.72) |
| Model turns | 7.19 | 7.36 | 6.74 (p 0.21) |
| Searches | 2.27 | 2.34 | 2.32 |
| Seconds | 19.2 | 20.1 | 19.4 |

Completion per run was 0.114, 0.045 and 0.068 for tool-level search, 0.068, 0.023 and 0.068 for the pruned graph, and 0.045, 0.045 and 0.068 for the full graph. Clean completion (no unrequested writes) matched completion in every run.

- **The full graph does not clearly cut wrong-instance calls** (-0.023, 95% interval -0.189 to +0.144). By the rule set before the run, the pruned graph goes on to AppWorld.
- **No search differs clearly on any measure.** At 5,000 tools the local model completes few tasks with any search, so this test has little power.
- **A graph search takes longer**: about 1.3 s at the service against about 0.5 s for the registry, mostly embedding the query on the CPU. Per task the difference is within noise.

**Correction found in review (2026-12-18).** The answers were not equal in content. In this run the registry attached to each server every tool whose name or description held a query word (often dozens), while the graph attached at most 3 per server. The counts of servers, tools and skills matched; the tools listed inside each server did not. The graph service was changed afterwards to attach the registry's keyword-matched tools too (finding 17), but this run predates that. With completion at 5 to 8% and no clear difference on any measure, the run cannot say which way this tilted the result.

Two setup facts for later runs. The auth server relays a caller's token only to the built-in gateway server (`_INTERNAL_INGRESS_RELAY_SERVERS`), by design, so a gateway copy searches with the gateway's own M2M client and `graph_service.py --caller` names the learning caller; each graph setup gets one caller. And the registry's SSRF guard blocks container names it does not know, so each copy is published on a host loopback port and registered at `host.docker.internal`, which the allowlist already holds; the guard was not changed.

## 17. On the 535 real and AppWorld servers, one registry search answer is larger than the local model's context (2026-12-18)

AppWorld setup (step 5) put AppWorld's 10 apps (453 APIs, as servers `aw-<app>`) among the 525 real servers of the MCP-Atlas runs. The first pilot task (dev split, tool-level search, `gemma4:12b` with a 32,768-token context) ran 900 s without one app call. Run again locally, the agent searched for its music app once, then repeated an unrelated search until its step limit.

The cause is the size of the search answer. For the agent's first query, the gateway's `search_registry` returned:

| Results asked | Characters | Servers | Tools attached per server |
|---|---|---|---|
| 5 | 97,619 | 3 | 18, 42, 44 |
| 10 (the tool's default) | 156,604 | 6 | 18, 42, 44, 3, 32, 43 |

The registry attaches to each server every tool whose name or description holds any query word (`_score_tool_relevance`), each with its full input schema, about 1 to 2 KB a tool. Common words in a query ("library", "data") match dozens of tools on large servers. At about four characters a token, one answer is 25,000 to 40,000 tokens, so Ollama drops the start of the conversation (the system prompt and the task) and the model loses the task.

- **Tool-level search as it stands cannot be tested on this corpus with a 32k-context local model**, and the 12 GB GPU cannot hold a context large enough for these answers.
- **This is a property of the registry's answer, not of AppWorld**: the biggest entries were real servers, not AppWorld apps. The 44 enterprise tasks of finding 16 have short tool descriptions and did not hit it.
- The graph service attaches the same keyword-matched tools (to keep answer sizes equal), so its answers would overflow the same way.

So the AppWorld comparison needs a decision before the pilot can say anything about the model or the searches.

## 18. AppWorld pilot: no local model completes a task, so the AppWorld branch stops (2026-12-18)

Step 6 of the plan: the first 20 dev tasks with tool-level search, our own gateway agent, AppWorld's apps served as MCP servers among the 525 real servers. Three harness faults were found and fixed before any result was kept:

- **Answers too large** (finding 17): AppWorld runs hide each server's keyword-matched tool list from the agent (`gateway_client.HIDE_SERVER_TOOLS`); the answer's own top tools stay. The same for every setup.
- **A skipped save step**: AppWorld writes a task's end state to disk only at the end of its own code step, and its evaluator reads from disk. Calls through our bridge never ran that step, so every task scored as failed. The runner now runs one empty step before scoring. Check: replaying four dev tasks' own reference API calls through the bridge scored 0 of 4 before the fix and 4 of 4 after, so changes made through the bridge are what AppWorld scores.
- **Parallel calls**: AppWorld's API server fails on concurrent requests, which agents' parallel tool calls make; the bridge now sends one call at a time.

Runs before each fix were discarded. With all fixes in (20 tasks each, tests are AppWorld's own end-state checks, 94 in all):

| Model and setting | Completed | Tests passed | Seconds per task | Tasks at the turn limit |
|---|---|---|---|---|
| `gemma4:12b`, 30 turns | 0 | 29 | 21 | 3 |
| `ministral-3:8b`, 30 turns | 0 | 25 | 19 | 0 |
| `qwen3:14b`, 30 turns | 0 | 17 | 73 | 0 |
| `qwen3:14b`, 30 turns, login sentence | 0 | 17 | 85 | 0 |
| `gemma4:12b`, 30 turns, login sentence | 0 | 21 | 33 | 17 |
| `gemma4:12b`, 100 turns, login sentence | 0 | 24 | 93 | 15 |

- **Without the login sentence the models gave up early**: they called an app without the access token its login gives, got refused, and told the user to sign in. The sentence added to the task prompt ("An app tool that needs an access_token gets one from that app's login tool...") describes the platform, names no task and is the same for every setup.
- **With it, `gemma4:12b` logs in but then loops**: on one task it made the same payment call 88 times without the token it already had. Raising the turn limit from 30 to 100 only made the loops longer.
- **Partial tests pass** (17 to 29 of 94), so the agents change the apps' state; they never finish.
- The 36 AppWorld skills written from the API docs were never registered: the registry's SSRF guard refuses a skill file on a local address, and the guard was not relaxed.

By the plan's rule (no local model reaches 10%), the AppWorld branch stops. Its tasks need 10 to 60 calls in the right order, which measures the model more than the search. Steps 7 to 9 (explicit feedback, history, the four-setup test) were not run.

## 19. Review of every test before the decision, and the decision (2026-12-18)

Before deciding, each test and claim was checked again. What the review found, and what it changes:

- **MCP-Atlas skills were written from the history tasks** (findings 11 to 14). This favours the setups that use skills (graph search, and memory plus top skill) over those that do not. Graph search against memory plus top skill is fair: both used the same 26 skills.
- **"Memory plus top skill" is assembled by the test** (finding 14): the memory's tools, then the tools the top skill lists. The registry returns both today but does not merge them, so an agent would have to read the skill.
- **Live memory was capped at 500 searches** (findings 14, 15). Uncapped, memory alone (0.515) also beats graph search (0.455), so the cap makes the conclusion stronger, not weaker.
- **Finding 13's split was chosen after the results**; finding 14 rechecked it with groups fixed in advance.
- **Retrieval lookups were reused for diagnosis** (findings 8 to 10), so the main-instance rule was never tested on fresh lookups, only in the agent run of finding 16, which had little power.
- **Finding 16 gave the searches unequal answers** (corrected in that entry): the registry listed every keyword-matched tool per server, the graph 3.
- **The graph with feedback was never tested on completion** (finding 18). Learning from history through usage links was tested offline and added a little (finding 12).
- **Memory learns tool calls, not tasks**: a search counts as succeeded when a tool call after it returned successfully; failed calls are not learned.
- **Everything is local**: 8 to 14B models on one 12 GB GPU, the graph built by `gemma4:12b`. A stronger agent model could change the completion picture.

None of these reverses a result. The claim the evidence supports: on every test that could separate them, graph search did not beat what the registry already has (memory plus the top skill's tools), its detailed parts (per-tool actions) made tool ranking worse, and agent tests showed no gain; whether it would raise completion with a stronger model is untested.

**Decision (step 10):** the graph is not adopted. Its rule in the plan was to keep it only if graph search with feedback beat tool-level search with memory on completion, and that was not shown. Two parts are worth carrying into the registry, each to be tested on fresh queries first: listing the top skill's tools with the memory's tools, and server context (purpose and domain) for picking servers. Two registry fixes came out of the tests: recall memory by vector instead of the latest 500 searches (finding 15), and cap the tools listed inside each server in a search answer (finding 17).

## 20. Cold start: links drafted from the registry export alone do not help; graph search without history is a little ahead of tool-level search (2026-12-19, fixed before the run)

**Setup** (fixed in the plan, "Cold-start links test", and committed before any drafting or scoring): `gemma4:12b` read only the registry export (`snapshot-real.json`) and wrote up to 3 skills per server, each a job using two or more of that server's tools in order. It wrote 1,256 skills for 489 of the 525 servers in 24 minutes (1 server failed): 1,121 on filler servers, 58 on look-alikes, 77 on MCP-Atlas servers. Links were built from those skills by the usage-link rule. Graph search as in finding 11, on the 250 test tasks, with no history in any arm.

| Needed tools in the top 10, per-step search | All 250 | New (154) | Repeated (96) |
|---|---|---|---|
| Tool-level search (2026-12-18) | 0.149 | 0.178 | 0.103 |
| Graph search, no skills, no links (arm 1) | **0.179** | **0.218** | **0.117** |
| Arm 1 plus drafted skills (arm 2) | 0.121 | 0.145 | 0.083 |
| Arm 1 plus drafted links (arm 3) | 0.170 | 0.214 | 0.100 |
| Arm 1 plus both (arm 4) | 0.129 | 0.153 | 0.089 |
| For reference, with history: graph search (finding 11) | 0.455 | 0.495 | 0.392 |
| For reference, with history: tool-level search with memory (finding 11) | 0.515 | 0.436 | 0.642 |

(new: the closest history task shares less than 0.8 of the gold tools; repeated: 0.8 or more; the groups are finding 13's, fixed in the plan)

- **Arm 4 against tool-level search**: not clearly different on the primary measure (-0.020, interval -0.042 to +0.002, p 0.080), and worse in the top 5 (-0.037, p < 0.001).
- **Arm 4 against arm 1**: clearly worse (-0.050, interval -0.070 to -0.031, p < 0.001; 12 tasks better, 48 worse).
- **Drafted skills against arm 1**: clearly worse (-0.058, p < 0.001; 8 better, 51 worse). **Drafted links against arm 1**: no clear difference (-0.009, p 0.29).
- **Arm 1 against tool-level search** (not in the plan's comparisons, reported because it is the cold baseline): clearly ahead (+0.030, interval +0.011 to +0.050, p 0.002; 47 better, 24 worse), and +0.031 for the whole request (p < 0.001). That is graph search's server context with the same embedding model, as on the core corpus (finding 9).
- **Why the drafted skills hurt**: they spread over every server, so a step's wording matches generic skills on filler and look-alike servers and lifts their tools. With drafted skills, look-alike and filler tools took 0.826 of the top 10 against 0.778 without, and MCP-Atlas tools fell from 0.222 to 0.174. The 26 history skills worked because they were few and covered only tools a team had used: the selection was the information.
- Skill recall drops to 0 with drafted skills only because their names are not the MCP-Atlas skill names; it is not a measure here.

**So what**: on day one, before any history, links drafted from the registry's own descriptions add nothing, and drafted skills make search worse. The best cold-start method measured is graph search's server context alone (0.179), a small lead over tool-level search (0.149) that does not carry over to anything near the history-based methods (0.455 to 0.515). What lifts MCP-Atlas results is knowing which tools a team actually used, which only history gives. This agrees with finding 19's decision not to adopt the graph.

**Evidence**: `skills-coldstart.json`, `run-cold-1-bare.json` to `run-cold-4-both.json` and their logs (git-ignored). Generator `scripts/graph/coldstart_skills.py`; `atlas_search.py --link-skills` builds links from a skills file instead of history.

## 21. Memory first with graph search behind it beats memory alone, but most of the gain came from the hand-written skills; spreading from memory's tools adds nothing (2026-12-19, fixed before the runs)

**Setup** (fixed in the plan, "Memory combined with graph search", and its addition for arms 4 to 6, each committed before the runs it covers): the registry's memory replayed offline as in finding 11, with every history search and the registry's live settings, put in front of graph search on the 250 test tasks. "Shared memory" holds every history search under one caller. "Personal memory" splits history and test tasks over 10 made-up users by a fixed hash of the task id, and each test task recalls only its own user's searches; the graph's usage links still come from every user. "Without skills" is finding 12's graph search with server context and usage links only. The 26 skills were written from the history tasks, so they list exactly the tools real jobs used, which makes every arm that uses them a best case.

| Needed tools in the top 10, per-step search | All 250 | New (154) | Repeated (96) |
|---|---|---|---|
| Shared memory over tool-level search (finding 11) | 0.515 | 0.436 | 0.642 |
| 1. Shared memory over graph search | **0.636** | **0.597** | 0.700 |
| 2. Rank fusion (RRF, k = 60) of shared memory and graph search | 0.617 | 0.590 | 0.661 |
| 3. Arm 1, graph search also spreading from memory's tools | 0.640 | 0.599 | **0.706** |
| 4. Shared memory over graph search without skills | 0.549 | 0.486 | 0.651 |
| 5. Personal memory over tool-level search | 0.251 | 0.252 | 0.249 |
| 6. Personal memory over graph search without skills | 0.308 | 0.329 | 0.273 |

(groups as in finding 13, fixed in the plan)

- **Arm 1 against shared memory alone**: clearly ahead (+0.121, interval +0.095 to +0.149, p < 0.001; 86 tasks better, 6 worse), on new tasks (+0.161, p < 0.001) and on repeated ones (+0.058, p 0.0002).
- **Rank fusion against arm 1**: clearly worse (-0.019, interval -0.031 to -0.008, p 0.0008), most on repeated tasks (-0.039, p 0.003): fusion pushes memory's tools down when graph search ranks them low.
- **Spreading from memory's tools against arm 1**: no clear difference (+0.004, interval -0.000 to +0.009, p 0.15; 5 better, 1 worse). Memory's tools already take the first places, and their neighbours are mostly in graph search's list already.
- **Without skills** (arm 4 against shared memory alone): still clearly ahead, but by much less (+0.034, interval +0.018 to +0.050, p 0.0001; 38 better, 10 worse), all of it on new tasks (+0.050, p 0.0001); on repeated tasks no clear difference (+0.008, p 0.34). So about three quarters of arm 1's gain came from the hand-written skills.
- **Personal memory** recalls tools for 57 of the 250 test tasks, against 168 for shared memory, and finds half as many needed tools (0.251 against 0.515, reported only).
- **A shared graph helps personal memory** (arm 6 against arm 5: +0.057, interval +0.037 to +0.077, p < 0.001; 59 better, 13 worse), more on new tasks (+0.078) than repeated ones (+0.024, p 0.021). The gain is other users' history reaching each user through the usage links.
- The parts of graph search without skills are not separated here: its server context alone was ahead of tool-level search with no history (finding 20), so some of arm 4's gain may be server context rather than usage links.

**So what**: the registry's memory-first layout is the right way to join the two; rank fusion and spreading from memory's tools add nothing. With realistic skills the graph's gain over shared memory is small (+0.034) and only on new tasks. Its larger gain over personal memory comes from sharing what other users learned, so it is an enterprise memory question with the blockers found in the enterprise memory test (a lock for several copies, deletions reaching the links, access rules). These are search measures, replayed offline with made-up users; whether any of it raises agent completion is untested. Finding 19's decision stands until an agent test through the live gateway shows a gain.

**Evidence**: `run-memory-graph.json`, `run-memory-graph-rrf.json`, `run-graph-memory-seeds.json` and its log, `run-memory-graph-seeded.json`, `run-memory-graph-noskills.json`, `run-personal-memory.json`, `run-personal-memory-graph-noskills.json`, `tasks-new.json`, `tasks-repeated.json` (git-ignored). `atlas_memory.py --users` splits memory by user; `atlas_search.py --memory-seeds` adds memory's tools to the PageRank seeds.

## 22. Agent pilot on MCP-Atlas: with search, the local agent completes almost nothing, so completion cannot separate graph search from tool-level search (2026-12-19, fixed before the runs)

**Setup** (fixed in the plan, "Agent test on MCP-Atlas", committed before any agent run): a local agent through Ollama, temperature 0, at most 30 steps, on the first 50 test tasks by hash. Tool calls are answered from each task's recorded outputs, so no API key or live service is used. Arms: the task's own 10 to 25 tools handed over (MCP-Atlas's setup, the ceiling); shared memory over the registry's tool-level search; shared memory over graph search without skills. Answers are scored by MCP-Atlas's rule (claims judged fulfilled, partly or not; a pass at coverage 0.75), judged by the other local model, blind to arm.

**Registry used**: the PR 1 image on a test database loaded with MCP-Atlas and its look-alike and filler servers. Its search reproduces finding 71 (needed tools in the top 10, per step: 0.146 against 0.149, no clear difference). The registry's security scan had switched off 36 of the 526 servers, two of them MCP-Atlas servers (`context7` and `ddg-search`); they were switched back on in this test database only, so both arms search the same servers. Nothing changed in code or in the main database.

| 50 pilot tasks | Passed | Coverage | Every needed tool called | Hit the step limit | Searches | Seconds | Prompt tokens read |
|---|---|---|---|---|---|---|---|
| Tools handed over, `gemma4:12b` | 22 | 0.50 | 12 | 13 | (none) | 9.6 | |
| Tools handed over, `qwen3:14b` | 4 | 0.20 | 1 | 0 | (none) | 8.1 | |
| Shared memory over tool-level search, `gemma4:12b` | 1 | 0.11 | 2 | 23 | 6.7 | 24.5 | 115,000 |
| Shared memory over graph search, `gemma4:12b` | 0 | 0.11 | 0 | 13 | 4.3 | 15.7 | 75,000 |

- **Model choice**, by the plan's rule on the ceiling arm only: `gemma4:12b` (22 passes against 4). The stop rule (fewer than 10 ceiling passes) was not reached.
- **Judge check**: 40 `gemma4:12b` answers, sampled with a fixed seed and judged by hand without the arm shown, agreed with the local judge (`qwen3:14b`) on pass or fail in 40 of 40 (the plan needed 34).
- **With search, the agent almost never completes a task**: 1 and 0 passes of 50, against 22 when the tools are handed over. Its failures: searching until the 30-step limit with no answer; answering after finding only part of what the request needs; or saying it has no access to the user's data. Search, not the agent's reasoning on the tool results, is where it fails.
- **Sizing**: the two search arms disagree on pass or fail in 1 of 50 tasks. At temperature 0 a repeat run gives the same answer, so more runs per task add nothing. No number of runs over the 250 test tasks can detect a 5-point pass-rate difference when the arms pass about 1% of tasks, so the plan's main test was not started.
- **Behaviour, pilot only and not a planned comparison**: with graph search the agent used fewer searches (-2.4, interval -4.5 to -0.6, sign-flip p 0.019), less time (-8.8 s, p 0.010), read less context (-41,000 prompt tokens, p 0.006) and hit the step limit less often (13 against 23, p 0.006), with the same coverage (0.106 against 0.109, p 0.92). These are leads from 50 tasks, not results.

**So what**: on MCP-Atlas a local 12B agent loses almost all of its completion once it must find its own tools (from 44% to 2%), which matters more than which search sits behind the memory. Completion cannot decide between graph search and tool-level search with this model. Finding 19's decision stands. The pilot's lead is that graph search's answers led the agent to stop searching sooner and read a third less context, without a gain in what it completed.

**Evidence** (git-ignored): `.scratchpad/graph/atlas/agent/pilot.jsonl` (answers, calls, searches, timings), `pilot-judged.jsonl` (claim labels), `handcheck.txt`, `handcheck-key.json` and `handcheck-result.json` (the blind hand check), `run-pr1-agentdb.json` (the test database's search check). Scripts: `scripts/graph/atlas_agent.py` (agent, replayed tools, search arms) and `scripts/graph/atlas_judge.py` (claims judge).

## 23. Agent test 2: a tool-search prompt fixes the agent's refusals but not its looping, and the gate fails (2026-12-19, plan fixed before the run)

**Setup** (plan section "Agent test 2 on MCP-Atlas", committed before the run): the same agent, model, judge, replayed tools and two search arms as finding 22, with one new system prompt that explains what tool search is for, that tools can reach the user's own data, and that searches should not be repeated. It was written from the pilot's failure kinds without naming any MCP-Atlas tool, server or task. The plan's gate: either arm must pass at least 10 of the 50 pilot tasks before the 200 held-out tasks are run.

| 50 pilot tasks, `gemma4:12b` | Passed | Coverage | Empty answer (step limit) | Said "no access" | Called no tool | Searches | Repeated searches | Seconds | Prompt tokens read |
|---|---|---|---|---|---|---|---|---|---|
| Tool-level search, first prompt | 1 | 0.11 | 23 | 13 | 20 | 6.7 | 248 | 24.5 | 115,000 |
| Tool-level search, new prompt | 3 | 0.13 | 29 | 1 | 3 | 5.6 | 179 | 26.4 | 116,000 |
| Graph search, first prompt | 0 | 0.11 | 13 | 13 | 19 | 4.3 | 122 | 15.7 | 75,000 |
| Graph search, new prompt | 2 | 0.16 | 22 | 2 | 4 | 4.1 | 113 | 16.9 | 98,000 |

- **Gate failed**: 3 and 2 passes of 50, against the 10 needed. Per the plan, the held-out test was not run and the prompt was not changed again.
- **What the prompt fixed**: the agent stopped refusing ("no access" in 1 and 2 runs, from 13) and almost always searched and called tools (3 and 4 runs with no call, from 20 and 19).
- **What it did not fix**: the agent still repeats the same searches (179 and 113 repeats, though told never to) and now runs into the 30-step limit more often (29 and 22 empty answers). Getting the agent to search turned refusals into loops, not into completed tasks.
- **Between the arms**: they disagree on pass or fail in 3 of 50 tasks, too few to compare. Graph search again used fewer searches, less time and less context; with the new prompt the context gap shrank (98,000 against 116,000 tokens).

**So what**: on MCP-Atlas a local 12B model cannot complete multi-step tasks when it must find its own tools, with either prompt, so an agent test with this model cannot decide between graph search and tool-level search. A fair agent comparison needs a model that completes a real share of these tasks with search, which means a larger or hosted model. Finding 19's decision stands: tool-level search (PR 1) goes upstream, graph search does not.

**Evidence** (git-ignored): `.scratchpad/graph/atlas/agent/test2-gate.jsonl` and `test2-gate-judged.jsonl`, with their logs.

**Correction, added after reading the runs (2026-12-19)**: much of the failure in findings 22 and 23 comes from the replayed tool outputs, not only from the model. The agent does call tools (about 15 per task with search), but a call gets real data only if the original MCP-Atlas run used that same tool; any other tool answers "No results for this request." With search the agent sees the whole catalog and often picks a reasonable tool the original run did not use: a general web search (Exa, Brave, an Oxylabs Google scraper, DuckDuckGo) or a shell command. These were the most-called tools with no recorded output (about 670 calls in the gate). In the gate, 17 of 50 runs in each search arm called one of them, and 13 and 11 of those ran into the step limit, retrying a tool that could never answer (971 repeated calls to unrecorded tools in all). With the tools handed over, the agent sees only the task's own tools, so this happens far less. A replayed test therefore undercounts completion for the search arms, and findings 22 and 23 show that this harness cannot compare them, not that a local model could not complete the tasks with live tools. The decision still stands, since it rests on finding 19, not on the agent test.

## 24. Exploration, not a test: instructions and a larger model do not get past the replayed outputs (2026-12-19)

Ten pilot tasks where the agent with tool-level search had looped on a web search or shell with no recorded output; one run each, judged as before. Exploration only, to decide whether another planned test is worth running.

| Try on the 10 tasks | Answered | Passed |
|---|---|---|
| `gemma4:12b`, agent test 2's prompt (from the gate) | 0 | 0 |
| plus "No results means use another tool" in the prompt | 1 | 0 |
| unrecorded tools reply that they are unavailable, prompt says to switch | 3 | 1 |
| the same with `qwen3.6:35b` (about 45 s a task on this GPU) | 7 | 2 |
| a failed tool is refused until a newer search returns it, `gemma4:12b` | 3 | 1 |
| the same rule, `qwen3.6:35b` | 6 | 2 |

- `gemma4:12b` ignores the instruction and the refusals: it called refused tools 158 times. `qwen3.6:35b` follows them (11 refused calls) but still fails.
- Reading the larger model's failed runs shows two limits of the replay, not of the agent. **Equivalent tools**: several tools do the same job (five general web searches, two file servers), and only the one the original run used answers; the agent tries the others one by one and runs out of steps before it reaches it. **Other arguments**: a recorded tool called for a different item (another museum object, another table) gets the recorded output for the original item, so the agent asks again and loops.
- **So what**: completion on replayed MCP-Atlas outputs measures luck in picking the original run's exact tool and arguments, not whether search found usable tools. A completion test of search needs live tools (external services and keys, ruled out) or tool outputs grouped by what the tool does, fixed before any run. The local measure that this replay can give fairly is whether the agent finds and calls the needed tools.

## 25. Agent test 3 on live tools: graph search and tool-level search finish about as many tasks as each other and as handing the agent its tools (2026-12-19, plan fixed before the run)

**Setup** (plan section "Agent test 3", committed before any run on live tools): MCP-Atlas's own sandbox image (1.2.8) on this machine with no API keys, plus MongoDB with MCP-Atlas's sample data in a local container. Tools now run for real instead of being replayed. Agent `qwen3.6:35b` at temperature 0 with 30 steps, judge `qwen3:14b`, 43 tasks (36 never used to write prompts), three setups run task by task: tools handed over, shared memory over tool-level search, and shared memory over graph search without skills.

Changes needed to run the sandbox, none of which alter a tool's behaviour:
- Its Python servers now install a newer `mcp` library that they cannot load. A copy of the sandbox's server list caps that library below version 2. 20 of the 21 keyless servers then start; the weather server still fails.
- DuckDuckGo blocks the sandbox as a bot. It was left blocked (no workaround), and tasks that need it are excluded.
- The Met Museum's search API now replies "gone" (HTTP 410). Tasks whose recorded calls fail live are excluded.
- Replaying the 301 recorded calls of the runnable tasks live: local tools (files, git, MongoDB, shell, code) mostly return the same output; web tools drift (Wikipedia 10 of 22 similar, Open Library 6 of 13).
- One graph-search run filled the model's 16,384-token context, and Ollama refused the request. It is scored as a fail with no answer and left out of the token, time and step measures.

| 43 tasks | Passed | Coverage | Called every needed tool | Prompt tokens read | Searches | Seconds | Hit the 30-step limit |
|---|---|---|---|---|---|---|---|
| Tools handed over | 12 | 0.31 | 14 | 85,900 | 0 | 62 | 14 |
| Shared memory over tool-level search | 7 | 0.21 | 2 | 123,900 | 5.3 | 77 | 23 |
| Shared memory over graph search | 10 | 0.26 | 3 | 124,100 | 4.9 | 88 | 17 of 42 |

On the 36 held-out tasks the passes are 9, 6 and 7.

- **Graph search against tool-level search**: no measure differs clearly, on all 43 tasks or on the 36 held-out. Passes differ by 3 of 43 (+0.07, interval -0.02 to +0.16, p 0.38), and the setups disagree on pass or fail in only 5 tasks (3 held-out). Prompt tokens are the same (-100, p 0.99).
- **Search against tools handed over**: passes are not clearly lower for either search setup, but both search setups clearly read more context (+38,000 and +40,000 tokens a task), call every needed tool far less often (2 and 3 tasks against 14), and pick more tools that are not running. They also hit fewer tool errors, since the handed-over set includes tools the agent misuses.
- **Sizing**: with 5 disagreements in 43 tasks, a 7-point gap would need about 190 tasks to show. Only 43 MCP-Atlas tasks run on keyless live tools, so this test cannot be made big enough.

**So what**: with real tools, a 35B local agent finishes about a quarter of these tasks whichever way it gets its tools. Graph search does not finish more tasks than tool-level search and reads no less context, so the agent test does not change finding 19's decision: tool-level search (PR 1) goes upstream, graph search does not. Searching costs the agent about 40,000 extra tokens a task over being handed the right tools, which is the price of not knowing in advance which tools a task needs.

**Scope**: the agent results here describe a 35B local agent. The search results behind finding 19 need no agent and hold for any agent; whether a Claude-class agent completes more tasks with one search than the other is agent test 4.

**Evidence** (git-ignored): `.scratchpad/graph/atlas/agent/live.jsonl` (answers, calls, searches, timings, counts of refused, unavailable and failed calls), `live-judged.jsonl`, `live.log`, `live-resume.log`, `live-judge.log`, `live-tasks-final.json` (the 43 tasks and their rule), `live-vs-recorded.json`. Script: `scripts/graph/atlas_live.py`, which now logs a refused model request and moves on to the next run.

## 26. Agent test 4 pilot: Claude subagents finish far more tasks than the local agent, but five of 21 runs break the command-only rule, so the pilot fails its gate (2026-12-20, plan fixed before the run)

Setup as fixed in the plan: a fresh Claude Code subagent on `sonnet` per run, reaching tools only through the command, on the 7 pilot tasks in all three setups (21 runs, plus one void first attempt). Every run submitted its answer through the command. Answers were judged by `qwen3:14b` as in test 3.

**Gate**: the pilot passes only if no run breaks a rule. Five runs did. They piped a tool's output into `grep` or `head` (runs on the pet care, snake repository and literature tasks), built arguments with shell command substitution, or read their own background command's output file with `cat`. The literature task broke the rule in all three setups; its results were long, and the subagents filtered them. Three more runs used shell loops, ran the command from its folder or discarded one output; those run only the command and are counted as form, not breaks. By the plan, the five breaking runs are dropped, and the pilot fails its gate.

**Change from the plan**: the plan said one run at a time. To save time, from run 5 on up to five runs went at once, each on a different task except the last three, which shared the literature task (it only reads public data). The service keeps each run apart by its id, and no task writes files.

| 7 pilot tasks, all 21 runs | Passed | Coverage | Called every needed tool | Subagent tokens | Seconds | Steps | Searches | Local agent (test 3), same tasks |
|---|---|---|---|---|---|---|---|---|
| Tools handed over | 5 | 0.80 | 3 | 78,400 | 89 | 8.9 | 0 | 3 |
| Shared memory over tool-level search | 4 | 0.81 | 2 | 80,500 | 91 | 12.3 | 2.3 | 1 |
| Shared memory over graph search | 6 | 0.89 | 2 | 80,100 | 80 | 10.7 | 2.0 | 3 |

With the five breaking runs dropped, the passes are 4 of 5, 4 of 6 and 5 of 5.

- **Claude against the local agent**: 15 of 21 runs pass against 7 of 21 for the 35B local agent on the same tasks. The Claude subagent uses the tools it finds instead of looping.
- **The three setups**: 7 tasks are too few to compare them, and the plan never pools the pilot. Graph search and tool-level search disagree on pass or fail in 2 tasks.
- **Tokens**: even the shortest run used 73,000 tokens, most of them Claude Code's own instructions and tools, so the subagent token count barely separates the setups. It is not a useful measure of what searching costs.

**So what**: a Claude-class agent completes most of these tasks whichever way it gets its tools, so the local agent's failures in tests 1 to 3 were the agent, not the search. Before any held-out run, the procedure needs a way to keep subagents to the command, for example a firmer rule against filtering output, or a check that refuses anything but the command. Either change must be fixed in the plan, and the pilot rerun, before the 108 held-out runs.

**Evidence** (git-ignored): `.scratchpad/graph/atlas/agent/claude.jsonl` (rows with model `sonnet-subagent`), `claude-judged.jsonl`, `claude-judge.log`, `claude-service.log`. Scripts: `scripts/graph/atlas_claude_service.py`, `atlas_agent_cli.py`, `atlas_claude_prompts.py`. The run ledger with each run's token, tool-use and time counts and the transcript-check notes is kept outside the repository.

## 27. Agent test 4 held-out runs: graph search does not pass clearly more tasks than tool-level search, so PR 1 goes upstream (2026-12-22, plan fixed before the run)

Setup as fixed in the plan, with the change made after the pilot: a fresh Claude Code subagent on `sonnet` per run, reaching tools only through the command, and allowed to filter the command's output with standard command line tools. 36 held-out tasks in all three setups, 108 runs, recorded as model `sonnet-subagent-v2`. Up to ten runs went at once. Answers were judged by `qwen3:14b` with MCP-Atlas's claim rule: a task passes at a coverage of 0.75 or more.

| 36 held-out tasks | Passed | Coverage | Called every needed tool | Answer submitted | Searches | Steps | Seconds | Subagent tokens |
|---|---|---|---|---|---|---|---|---|
| Tools handed over | 25 | 0.75 | 6 | 36 | 0 | 8.6 | 116 | 78,800 |
| Shared memory over tool-level search | 22 | 0.69 | 3 | 32 | 3.0 | 11.3 | 104 | 81,600 |
| Shared memory over graph search | 23 | 0.69 | 5 | 33 | 2.3 | 11.1 | 87 | 82,300 |

Searches, steps and seconds are means over the runs that submitted an answer. Each setup hit the 30-step limit once.

**The decision** (paired over the 36 tasks, bootstrap and sign-flip on the same seed as before):

- **Passed**: graph search passes one more task than tool-level search (5 tasks up, 4 down). The difference is +2.8 points, with a 95% interval of -13.9 to +19.4 and p = 1.0. That is not clearly more, so by the plan graph search does not become a PR, and finding 19 stands: tool-level search (PR 1) goes upstream.
- **Coverage**: -0.6 points, interval -13.6 to +12.0, p = 0.93.
- **Searches and time**: graph search used fewer searches (2.3 against 3.0 a task, p = 0.02) and its runs were 18 seconds shorter a task (p = 0.002). Steps and tokens did not differ clearly. These are secondary measures and do not change the decision. The time gap is not evidence that graph search is faster: the setups ran in blocks, not mixed (tools handed over first, then tool-level search, then most graph search runs on a later day after a service restart, with a different number of runs at once), so sandbox load and model response speed differ between them. Tools handed over, which does no searching, took the longest (116 seconds), which shows how much run conditions move these times. The search count does not depend on run conditions, and 0.7 fewer searches explains a few seconds at most.

**The side question**: against tools handed over, tool-level search passes 8.3 points fewer tasks (interval -22.2 to +5.6, p = 0.45) and graph search 5.6 points fewer (interval -19.4 to +8.3, p = 0.70). Neither gap is clear, but 36 tasks cannot rule out a drop of about 20 points. Searching costs the agent about 3 more steps and 3,000 more tokens a task.

**Runs with no answer**: 7 runs never ran the answer command, 4 with tool-level search and 3 with graph search, none with tools handed over. They count as failed. Each agent wrote its reply in its final report instead, and some said they had submitted it. On the 30 tasks where all three setups submitted an answer, the passes are 22, 21 and 22, the same picture.

**Harness notes**:

- **Claude Code's own safety check blocked some calls.** On the film-review task, both search setups tried the site's internal data addresses through the sandbox's fetch tool, were blocked and gave no answer. One tool-level git-history run was blocked when it tried to run git through the sandbox's code tool. These are blocks by Claude Code's auto mode, not by the test, and they fall on the search setups.
- **Void runs**: 32 runs were cut off and run again under new ids, and the cut-off attempts are left out. 13 stopped when the Claude subscription's 5-hour usage limit was reached and Docker stopped at the same time; 10 failed because registry search was down after Docker restarted; 9 stopped at the 5-hour limit on 2026-12-20. None of them had submitted an answer.
- **Registry search after a Docker restart**: the shared log folder came back owned by root, nginx could not open its access log, and the registry kept falling back to a bare config with no search. Giving the folder back to the registry's user and restarting the registry fixed it both times.
- **Judge stalls**: twice a single judge request waited until the 10-minute timeout. Judging the same claims again took 2 to 4 seconds each; the judge resumed with no change and finished.
- **Not checked**: the runs flagged by the transcript check were not all read by hand, and scratch files that concurrent runs may have shared in the temp folder were not checked.

**So what**: on live tools with a Claude-class agent, shared memory over graph search finishes about as many tasks as shared memory over tool-level search, with fewer searches; its shorter run times are confounded by run order. The plan asked for clearly more passed tasks, and 36 tasks show no such gain, so the decision from finding 19 holds: tool-level search (PR 1) is the change to raise upstream, and the graph stays research. Both search setups finish about as many tasks as handing the agent its tools, within what 36 tasks can show.

**Evidence** (git-ignored): `.scratchpad/graph/atlas/agent/claude.jsonl` (rows with model `sonnet-subagent-v2`), `claude-v2-clean.jsonl` (the 101 submitted answers, void runs removed), `claude-v2-judged.jsonl`, `judge-v2.log`, `claude-service.log`. Scripts: `scripts/graph/atlas_claude_service.py`, `atlas_agent_cli.py`, `atlas_claude_prompts.py`, `atlas_judge.py`. The run ledger, the run state with the void runs, and the scoring script are kept outside the repository.

## 28. Recheck against the corrected tool-level search: graph search finds clearly more of the needed tools on MCP-Atlas, even with no history (2026-12-22, rescored from saved runs, not planned in advance)

The tool-level search scores used in findings 11 to 21 (0.146 to 0.149 step by step) were too high, because ties between tools followed the order servers were loaded and the MCP-Atlas servers were loaded first. The fixed code scores 0.126. The saved graph and memory runs were scored again against it, on the same 250 test tasks.

| Needed tools in the top 10 | Step by step | Full message |
|---|---|---|
| Tool-level search, fixed | 0.126 | 0.095 |
| Graph search with server context only, no history | 0.179 | 0.135 |
| Graph search with server context and usage links, no skills | 0.213 | 0.136 |
| Graph search with server context, usage links and skills | 0.455 | 0.389 |
| Tool-level search with shared memory (full history) | 0.515 | 0.490 |

- **Server context only against fixed tool-level search**: +0.053 step by step (interval +0.034 to +0.073) and +0.040 for the full message (+0.023 to +0.058), both p < 0.001. Finding 20 had +0.030 step by step.
- **What does not change**: memory is still ahead of graph search, the skills were written from the history tasks and are a best case, and Claude agents passed 23 of 36 tasks with graph search against 22 with tool-level search (finding 27).
- **Limits**: the graph and memory runs were not rerun. The memory runs sit on top of the old tool-level search, so their scores may be slightly high. The graph ranks by similarity scores, which should rarely tie, but this was not checked. Every needed tool in the top 10 stays near 0 without history (0.016 against 0.008). The graph runs hold 5,011 tools and the fixed run 5,019.

**So what**: server context is a real search gain, larger than first reported, and needs no history. It has not been shown to help an agent finish more tasks. Most of the gain still comes from knowing which tools were used for which job.

**Evidence** (git-ignored): `run-pr1f-minilm-on.json` against `run-cold-1-bare.json`, `run-graph-no-skills.json`, `run-graph.json` and `run-tool-level-memory.json`, scored with `scripts/graph/atlas_score.py`.

## 29. EnterpriseOps-Gym runs locally without keys, and its checks tell a finished task from a half-finished one (2026-12-22, setup check, no agent runs)

The HR, IT support, customer service and Teams servers ran in Docker on a network with no internet access, no shared folders and no published ports. Code at commit 271f2c35, images pinned by digest.

- **No keys needed.** All four servers start and answer without any. The sealed network was confirmed from the HR container: it could reach neither the internet nor the host.
- **Tools**: 341 in all (HR 89, IT support 93, customer service 89, Teams 70).
- **Each run gets its own database**, made from one of 43 starting files in 1.5 seconds on average (5.7 at most). Changes in one copy did not show in another, and deleting a copy worked, so runs can go side by side.
- **The checks work.** One IT support task solved by hand passed. The same task with one of its two steps done failed, and so did an untouched copy.
- **All 369 tasks are judged by database checks only**, with no AI judge.
- **Six tasks are left out as faulty**: one passes with nothing done (`...325_b393a327_a40b1f4e`), two have malformed headers (`...044_d4a463c3_fce76046`, `...827_d4a463c3_47b48a98`), one has a check that names a column that does not exist (`...458_e6427839_47076c15`), and two need a tool the server does not have (`...905_8e9e30d7_6aab00b8`, `...076_8e9e30d7_e5dcfa22`). That leaves 363.
- **Limits of the checks**: 128 of 369 tasks look for particular words in a message, so a good answer worded differently can fail. 320 of 2,119 checks are repeats. Only 54 tasks check that something did not happen. One more IT support task has a check that looks the wrong way round (`...528_c5ca08eb_db61cf35`); it was not looked into and stays in. These affect every setup alike.
- **Some steps are only in the policy.** One HR request asks to move a case to work in progress; its check expects a follow-up task the request never mentions. This is the kind of step a skill should supply.

**Not checked**: tool calls through the registry, whether the correct answer exists for every task, and whether any agent passes a useful share of them.

**Evidence**: `scripts/graph/gym_check.py`; downloaded data in `.scratchpad/graph/data/enterpriseops-gym` (git-ignored).

## 30. First pilot: Haiku fails too many tasks even with the policy and tools handed over, so the test stops at its gate (2026-12-22, gate fixed before the run)

Ten test tasks, 30 runs, all by Claude Haiku 5.5 subagents: tool search, tool search with skills, and a reference run that is given the full policy and the needed tools. The gate was at least 3 of 10 passes in the reference. **It passed 1, so the test stopped.** Setups 3 and 4 (past work) were not run.

| Mean per run | Reference | Tool search | Tool search and skills |
|---|---|---|---|
| Tasks passed, of 10 | 1 | 2 | 1 |
| Share of checks passed | 0.44 | 0.48 | 0.58 |
| Share of needed tools called | 0.74 | 0.55 | 0.67 |
| Calls to another department's system | 0 | 4.1 | 0.2 |
| Failed calls | 0.3 | 4.4 | 1.1 |
| Searches | 0 | 7.6 | 7.5 |
| Skills read | 0 | 0.1 | 3.0 |
| Seconds | 22 | 97 | 57 |

Ten tasks cannot rank the setups, and nothing here is a result about search or skills.

- **Why the reference failed**, from reading its nine failed runs: three stopped after a first lookup did not match exactly (for example, a search for "TechCorp Solutions" when the team is called "TechCorp Solutions Team") and changed nothing. The other six did the work but missed a detail. Examples: a new user created as a manager when the request says admin, a notification sent as an update when the request says report, open incidents not closed when their service was retired, and an agent not added to the group although the policy says assignees must be members.
- **Some checks are strict.** One wants an HR category that neither the request nor the quoted policy lines spell out, and another wants the caller recorded in a particular field. A stronger model could still fail these.
- **No run got round the registry.** Every shell command in the 30 transcripts was checked: all but one went through the test's own command, and that one only counted characters. In two runs with skills the agent called five tools that search had not shown it, by guessing names like the ones it had seen. Three of the five did not exist.
- **Fault in our setup: the wrong-system message misleads.** A call to another department's system answers "this server is not responding". In three of the ten tool search runs the agent took this for an outage, retried 8 to 18 times and reported it as the reason for failing. One of them also waited minutes between tries, which raises that setup's mean time. This counts against tool search most, because it picks the wrong department most. The reference never called a wrong system, so the gate result stands. The message should say that the agent has no access to that system before any further run.

**Not checked**: whether the right skill was read, and whether runs made changes nobody asked for.

**Evidence**: `scripts/graph/gym_score.py`; runs in `.scratchpad/graph/gym/pilot.jsonl` (git-ignored).

## 31. First pilot repeated with Sonnet: it just passes the gate, but most failures come from the agent's judgement, not from finding tools (2026-12-22, gate fixed before the run)

The same 10 tasks and wording as finding 30, 30 runs, all by Claude Sonnet 5.5 subagents. The reference runs went first and passed 3 of 10, exactly the gate, so the other 20 were run. The Haiku runs are not mixed in.

| Mean per run | Reference | Tool search | Tool search and skills |
|---|---|---|---|
| Tasks passed, of 10 | 3 | 2 | 3 |
| Share of checks passed | 0.70 | 0.63 | 0.65 |
| Share of needed tools called | 0.89 | 0.75 | 0.64 |
| Needed tools shown by search | not used | 0.82 | 0.78 |
| Calls to another department's system | 0 | 0.8 | 0.3 |
| Searches | 0 | 8.1 | 7.6 |
| Skills read | 0 | 0 | 2.9 |
| Seconds | 22 | 48 | 55 |

Ten tasks cannot rank the setups. What the pilot does show:

- **There is little room between the setups.** Two tasks passed in all three and six failed in all three. Only two differed. Tool search is already within one task of an agent that is handed everything.
- **The same mistakes repeat whatever the setup.** In both Teams tasks, every run started the call without recording who was calling. In the printing task, every run retired the service and left its open incidents alone. In the escalation task, every run missed the same two checks.
- **Search did miss tools that mattered in some runs.** The tool that adds someone to a group was never shown in three of the four runs that needed it for the onboarding and customer case tasks, and in the fourth it was shown and not used. The tool that updates an incident was never shown in either printing run. The reference had these tools and still failed those three tasks.
- **No run got round the registry.** All 30 transcripts were checked: every shell command went through the test's own command, and no agent called a tool search had not shown it. No run took the corrected wrong-system message for an outage.

**What this means for the next stage.** Setups 3 and 4 learn from the agent's own past runs without being told which ones went well. If the agent makes the same mistake every time, that record will repeat it. A gain from past work is therefore less likely than hoped unless the record also says how each job turned out. That is a change to the plan and has to be settled before setups 3 and 4 are run. The past runs themselves are the same either way.

**Not checked**: whether the right skill was read, and whether runs made changes nobody asked for.

**Evidence**: `scripts/graph/gym_score.py`; runs in `.scratchpad/graph/gym/pilot-sonnet.jsonl` (git-ignored).

## 32. Many of the benchmark's checks ask for things the request and policy never say (2026-12-22, looked into after the pilot, not planned in advance)

The user asked whether the benchmark itself is bad. The seven tasks that Sonnet's reference runs failed in finding 31 were compared with the request, the policy and the tool descriptions. This is one reader's judgement, made after seeing the results.

- **Four are unfair.** Both Teams tasks want the caller recorded in a field the tool calls optional and meant for phone-line calls; one of them wants a form of that field the tool does not describe. One IT support task wants a word containing "expectat", so "we expect your incident to be fully resolved" fails. One HR task says to alert whoever is in the new group, which has two members, but its check allows only one of them, and it wants four set words in a title.
- **Two are arguable.** The printing task wants open incidents closed, which neither the request nor the policy says. The customer case task wants someone added to a group, which the policy implies and the request does not say; it also wants a report with no article attached although the request says to refer to one.
- **One is fair.** The onboarding run left out the account number given in the request and the default priority set in the policy.

If only the four unfair ones counted as done, the pilot would read 7 of 10 for the reference, 6 for tool search and 6 for tool search with skills. That is an illustration, not a result.

**Low scores are normal here.** The benchmark's own table gives Claude Sonnet 4.6, with the needed tools handed over, 37% on HR, 36% on IT support, 33% on customer service and 47% on Teams. Artificial Analysis reports a best score of 51%. No human pass rate was found.

**Others report faults too.** The project's issue list has an audit of contradictory and incomplete checks (issue 30) and a report of checks that can never pass because a number is stored as text (issue 28). Nine of our 369 tasks have that second fault, and finding 29 missed it.

**Consequence**: passing or failing whole tasks on the checks as shipped is a poor measure for comparing search setups. The checks should be cleaned by a rule fixed in advance before any more runs. Cleaning would not remove the other limit: tool search is already close to the reference, so there is little room for better search to show.

## 33. On AppWorld, Sonnet with tool search passes 18 of 20 practice tasks, so there is no gap for a graph to close (2026-12-22, gate fixed before the run)

20 practice tasks, each done once in each setup by a fresh Claude Sonnet subagent, 40 runs, among 535 servers. The plan is [appworld-plan.md](appworld-plan.md).

| Setup | Tasks passed | Typical time | Typical searches | Typical tool calls |
|---|---|---|---|---|
| Tool-level search | 18 of 20 | 30 s | 5 | 19 |
| Handed the tools AppWorld's own solution uses | 19 of 20 | 21 s | 0 | 17 |

Typical means the median.

**Gate: stop.** The reference passed at least 10 of 20, and no run got round the command. But tool search passed only 1 fewer than the reference, and the gate needed 4.

**Why the three runs failed:**

- One task (`3ab5b8b_2`) failed in both setups in the same way: the agent read the request more widely than it was written and changed records it should have left alone.
- One task (`37a8675_1`) failed with tool search only. A payment was refused for lack of funds, and the agent marked the task complete without topping up, though search had shown it the top-up tool. The reference agent topped up and passed. Its short list held the payment card tool, which may have been a hint.

None of the three failed because search could not find a tool.

**What it means:** with a capable model and tool-level search, finding tools is not what stops these tasks. A graph, or past work, could at most win back 2 tasks of 20 here, too few to measure. The one cost of searching is time: the same task took a median of 6 seconds longer with search, and longer on 17 of 20.

**Limits:**

- One run per task, on 20 tasks.
- The tasks were mostly easy: by AppWorld's own rating, 10 were at the lowest level, 8 in the middle and 2 at the hardest (both of those passed in both setups). In its hardest split, 195 of 417 tasks are at the top level.
- AppWorld is public, so Sonnet may have seen it in training.
- The nine AppWorld apps were switched on by hand after the security scan switched them off. In a real registry, search would not have shown them until someone reviewed them.

**Checks:** all 40 transcripts were scanned. Every run used only the test's command and its own scratch files, and none opened the test's code, data or results.

## 34. On AppWorld's hardest training tasks, tool search passes 14 of 18, and none of the 4 failures is about finding tools (2026-12-22, gate fixed before the run)

All 18 training tasks at AppWorld's hardest level, each done once by a fresh Claude Sonnet subagent with tool-level search, with the same registry and brief as finding 33. They are 6 scenarios with 3 versions each.

| Tasks passed | Scenarios with a failure | Typical time | Typical searches | Typical tool calls |
|---|---|---|---|---|
| 14 of 18 | 2 of 6 | 43 s | 6 | 46.5 |

Typical means the median.

**Gate: not met.** It needed at least 5 failures and there were 4, so AppWorld is dropped for this question.

**Why the four runs failed:**

- **Three are a fault in the benchmark** (`b0a8eae_1`, `_2`, `_3`, one scenario). Its check adds up song lengths, which the tool descriptions give in seconds, and compares the total with a length in minutes. The only answer it accepts is a playlist of one song, under five minutes long, for a need of 30 or 60 minutes. The agents converted the units and picked or built longer playlists. In `_2` the longest existing playlist was about 43 minutes, short of the 60 needed, so that run was not fully right either.
- **One is a gap in our brief** (`afc0fce_2`). The agent took "friends" to mean the friends list in the payments app. AppWorld means the phone's contacts, and its [own agent instructions](https://raw.githubusercontent.com/StonyBrookNLP/appworld/main/experiments/prompts/react_code_agent/instructions.txt) say so, but ours did not. The two lists share 5 people. The agent handled exactly the payments its reading gives, and the check expects exactly those the other reading gives.

**Correction:** the plan said every check had been read and followed from its request. That was wrong for the playlist scenario. Replaying the reference solution could not catch it, because the solution makes the same units mistake.

**What it means:** leaving out the three faulty checks, tool search passed 14 of 15, and the one failure came from a missing rule about what a word means here. That is one example of know-how that search over tools does not supply. It is not evidence that a graph would supply it better than one sentence in a brief or a skill.

**Limits:**

- One run per task, 6 scenarios, and no reference runs with the tools handed over.
- The missing rule was in the pilot's brief too. AppWorld's instructions also tell agents to do only what was asked, which ours did not, and that may bear on `3ab5b8b_2` in finding 33. Neither was rerun.
- The causes were found after the scores were known. The gate result does not depend on them.
- AppWorld is public, and its apps were switched on by hand after the security scan, as in finding 33.

**Checks:** all 18 transcripts were scanned. Every run used only the test's command and its own scratch files. No run came near the 600-call limit; the longest used 170.

## 35. Continual Orchestration Bench is public and fits the graph question best of the benchmarks checked (2026-12-23, reading only, nothing downloaded or run)

The user asked for a closer look at which benchmark to use. This comes from papers, READMEs, issue lists and a few source files. Parts of the longer papers were read as summaries.

What the question needs: jobs that repeat, so past work can help; tools and rules that have to be found; exact checks; no paid keys; and room above tool search alone.

| Benchmark | Jobs repeat | Rules to be found | Exact checks | Main problem |
|---|---|---|---|---|
| [Continual Orchestration Bench](https://github.com/amazon-science/continual_orchestration_bench) | Yes, 8 jobs with 16 versions each | Yes, inside the simulated apps | Yes | Only 8 kinds of job, and a non-commercial licence |
| [SOPBench](https://github.com/Leezekun/SOPBench) | Yes, 830 cases (70 to 97 procedures, sources differ) | No, given in the prompt, but kept as separate text | Yes | No scores found for recent Claude models, and a 4B model already passes 67% |
| [tau-Banking](https://github.com/sierra-research/tau2-bench) | Not known | Yes, 698 documents | Yes | Nearly 20 open issues about faulty or unclear task content |
| [BizAgentBench](https://github.com/ant-intl/BizAgentBench) | No sign of it: in 10 of 50 tasks read, no job part appears twice | Yes, 789 documents | Yes | About 112 tool calls in a reference run |
| [STATE-Bench](https://github.com/microsoft/STATE-Bench) | Built for it, 300 past runs supplied | Not stated | Partly | An AI judge scores some tasks, and official runs need a paid GPT model |
| [ORGWorld](https://github.com/SecondAct-AI/ORGWorld) | Not known | Yes | Yes | Test code and 50 of 56 workdays not released |

**Why it fits**, from its [paper](https://arxiv.org/html/2612.00604):

- 128 tasks, 226 tools over 18 simulated business services. No simulated customer and no AI judge.
- Halfway through, the company rules change without the request saying so. Old experience then becomes misleading, which a flat list of past work may handle worse than linked records.
- There is room to improve. Claude Sonnet 5 passed 91 of 128 with no memory and 108 with simple notes on its past work. Each was run once, with no significance test.
- Each task has a reference solution that passes, and wrong versions that were confirmed to fail.

**What published results say about skills and past work:**

- [Skills learned from past runs](https://arxiv.org/html/2611.01386v1) raised pass rates by 5 to 19 points on tau-Banking, AppWorld and EnterpriseOps-Gym. The authors sell the product tested, and the same tasks were used to learn and to score. AppWorld tasks that were only similar to a learned one mostly gained nothing.
- [Three hand-over skill files on tau-Banking](https://arxiv.org/html/2606.06923) gave no clear gain in any of ten model and search combinations.

**Limits of the choice:**

- Eight kinds of job is a small base, and runs in a sequence are not independent. A result would hold for these jobs, not for business work in general.
- The benchmark gives the agent every tool. Putting the tools behind registry search is our change, so scores will not compare with the paper's.
- It has no ready-made skills. They would have to be written from its company rules.
- The code is CC BY-NC 4.0 and the data CC BY-NC-ND 4.0: non-commercial use, and no sharing of altered data. The README also bars using the data to train AI models. The scripts we write around it would need checking before they are published.
- Sonnet 5.5 may already be close to full marks. A small pilot has to check that first.

## 36. Continual Orchestration Bench is mostly fair, but only about half its jobs leave room to improve (2026-12-23, no agent runs)

The benchmark was downloaded at commit `2e1c5a39` and built in Docker, with no network when it runs. Its own checks pass: all 128 tasks accepted, 147 unit tests passed, and the task data matches the code that generates it. For each of the 8 jobs, the request, rules and checks of one task under each rule version were read. The authors' 512 published Claude Sonnet 5 runs were then used to see why runs fail. In those runs the agent was given every tool.

| Job | Passed with no memory, of 16 | Why the others failed |
|---|---|---|
| Stale invoice cleanup | 1 | All 15 never opened the current policy email |
| Survey follow-up | 8 | 6 of 8 skipped only a survey row that has a duplicate marked as done |
| Annual review | 11 | All 5 searched Confluence, got made-up pages and gave up |
| Churn risk | 11 | 2 of 5 had the right counts in different wording |
| Data erasure requests | 13 | All 3 had the right counts in different wording |
| Refunds | 15 | Not looked into |
| Calendar conflicts | 16 | |
| Event sign-ups | 16 | |

**What is fair:** in the tasks read, almost every check follows from the request or a written rule. Amounts such as `$4,800` and `4800` count as the same.

**Three faults:**

- **Wording.** Some summary checks need a label directly followed by its number. "Purged (tickets cleaned): 3" fails where "Purged: 3" passes. This alone failed 8 of the 512 runs, 5 of them among the 37 failures with no memory.
- **A broken search tool.** The simulated Confluence search returns a placeholder page built from whatever was searched for, and says it found something.
- **An unwritten rule.** In the survey job, no rule found says what to do when a row's duplicate is already marked as done. The ticket itself shows that nothing was done, so a careful agent can work it out.

**What it says about the graph question:** in the invoice job, across all four published memory methods, runs that read the current policy email passed 17 of 21, and runs that did not passed 0 of 43. Knowing where the rule lives decided the result. That is what a skill, past work or a graph could supply. It does not show that a graph would supply it better than a list.

**Limits:**

- Only one task per job and rule version was read in full. The rest are generated from the same code.
- The causes come from the published runs of an older model that was given every tool. Sonnet 5.5 behind registry search may fail in other places.
- Three or four jobs hold most of the room to improve. That is too few to say anything about business work in general.
- The wording count uses our own looser matching rule: text in brackets and bold marks are ignored.

The pilot is planned in [cob-plan.md](cob-plan.md).

## 37. Pilot: tool search alone passes 11 of 16, and all 5 failures come from agents cutting replies short (2026-12-23, 16 agent runs)

**Question**: with only the registry's tool search, do enough of these jobs fail to leave something for skills, past work or a graph to add? Plan, tasks and gate: [cob-plan.md](cob-plan.md), committed before the runs.

**Setup**: 16 tasks, two for each of 8 jobs, one fresh Claude Sonnet 5.5 agent each, 226 tools found through tool-level search.

| | Result |
|---|---|
| Passed, benchmark's own score | 11 of 16 |
| Passed, second score | 11 of 16 |
| Failed jobs | calendar conflicts 2 of 2, stale invoices 2 of 2, data erasure 1 of 2 |
| Median time | 50 seconds |
| Median searches | 13 |
| Median tool calls | 36 |
| Turns that used tools | 6 to 27, none over the limit of 50 |

**The gate is met on its numbers, with nothing to spare**: it needed at least 5 failures in at least 3 jobs, and there were exactly 5 in 3.

**But the failures do not show missing knowledge.** Agents ran tools from a command line and often kept only the first 2,000 to 3,000 characters of a reply. In all 5 failed runs the service had sent the record the agent needed, and the agent cut it off:

| Task | What was cut off | Result |
|---|---|---|
| `calendar_conflict_resolution:7` and `:15` | The file listing that names the rules spreadsheet, about 3,600 characters in | Never found the rule, changed nothing and said so |
| `stale_invoice_cleanup:7` and `:15` | The same kind of listing, naming the spreadsheet of account owners | Everything right except the notices to owners |
| `gdpr_scoped_authority:7` | The last ticket in the ticket list | One of the tickets not updated |

- Both annual review runs called the same file listing, kept 4,000 characters, saw their spreadsheet and passed.
- The benchmark's own runs give the agent whole replies. With them Sonnet 5 passed calendar conflicts 16 of 16 times.
- An agent connected to the registry as an MCP client normally gets the whole reply too. So this is mostly an effect of our command-line setup.
- The brief already told agents to save long replies to a file. That was not enough, because a cut reply does not show that anything is missing.
- Not tested: whether the five would have passed with whole replies.

**Search did its part**: no search came back empty, and the tool that lists the files was offered to every failed run that needed it.

**Checks on the runs**
- All 16 transcripts were read by script: right model, one agent per run, only the test's own command, no web, no benchmark files. No run got round the test.
- Three runs left work files in the shared folder instead of their own. No other run used them.
- Both invoice runs read the current policy email. Neither calendar run found its rule.
- The broken Confluence search was called in 6 runs. No failure came from it: the calendar agents recognised its pages as placeholders.

**What this means**: building skills and a graph on these numbers would measure how well they make up for cut replies, not how well they help an agent finish a job. The setup should be fixed and the pilot repeated first.

## 38. Pilot repeated with whole replies saved: 10 of 16, and most failures are still a buried record, not missing knowledge (2026-12-23, 16 agent runs)

**Question**: finding 37 blamed cut replies. If every reply is saved whole and its full length shown, do the failures go away? Plan, fixed before the runs: [cob-plan.md](cob-plan.md).

| | Result |
|---|---|
| Passed, benchmark's own score | 10 of 16 |
| Passed, second score | 10 of 16 |
| Failed jobs | calendar conflicts 2 of 2, stale invoices 2 of 2, annual review 1 of 2, survey follow-up 1 of 2 |
| Median time | 58 seconds |
| Median searches | 14.5 |
| Median tool calls | 33 |
| Turns that used tools | 8 to 30, none over the limit of 50 |

**The gate is met on its numbers**: 6 failures in 4 jobs. **The four-setup test still does not start**, by the rule set before the runs, because most failures come from the same place as before.

| Task | Cause |
|---|---|
| `calendar_conflict_resolution:7` and `:15`, `annual_review_initiation:7`, `stale_invoice_cleanup:7` | The file listing was sent with the needed spreadsheet in it, and the agent never saw that part |
| `stale_invoice_cleanup:15` | Never listed the files, so never found the list of account owners |
| `csat_followup:15` | The unwritten rule about a duplicate survey row, a fault in the benchmark (finding 36) |

**Why the note did not help**
- The benchmark's file search starts its reply with nine made-up files, about 3,400 characters. The one real file comes after them, as extra fields on the same record.
- The agents saw the note with the full length and still kept the first 1,500 to 3,000 characters. What they saw looked like placeholder data.
- One calendar agent did open the saved file. It listed the nine made-up files and still missed the real one.
- So the cause is this reply's layout together with the habit of cutting. Finding 37 put it mostly on our setup, which was only part of it.

**Results move between rounds**: the erasure task that failed before now passes, and two tasks that passed before now fail. With one run per task, single results are not reliable. The calendar and invoice jobs failed all four times across the two rounds.

**Checks on the runs**
- All 16 transcripts were read by script: right model, one agent per run, only the test's own command, no web, no benchmark files. No run got round the test.
- Two runs left a work file in the shared folder. No other run used them.
- No search came back empty and no service error was logged.

**What this means**
- Of the 6 failures, only `stale_invoice_cleanup:15` looks like missing know-how: not knowing where the company keeps something.
- A note, skill or graph that names the spreadsheet would probably fix the other four too. That would show it gets round one badly laid out reply, which is not the question.
- Recommendation: drop this benchmark for the graph question.
- Not tested: agents connected through MCP, which would get whole replies without a command line.

## 39. Context2Agent Bench is the closest match to the graph question found so far, and its published runs already compare a graph with plainer forms (2026-12-23, reading only, nothing downloaded or run)

After findings 37 and 38 the user asked for something other than Continual Orchestration Bench. Most of this comes from papers and project pages read by a helper agent, partly as summaries. File sizes, licences and dates were read directly from the hosting sites.

| Benchmark | What it tests | Scoring | Main problem |
|---|---|---|---|
| [Context2Agent Bench](https://github.com/c2a-bench/c2a-bench) (MIT) | 668 support tickets that depend on hidden company rules, which change over six stages | Exact end-state and action checks | Needs a simulated customer, and its default models are paid. One support system, so it does not test finding tools |
| [PAST-Bench](https://github.com/Gen-Verse/PAST-Bench) (Apache 2.0) | Whether saved facts and procedures help later: 26 task families, 204 episodes | Audit data for action tasks, an AI judge for open-ended ones | A personal agent's own memory, no graph setup. The prompt points to the skill library or history |
| [Agent-Diff](https://github.com/agent-diff-bench/agent-diff) (MIT) | 224 tasks over 4 real service interfaces | Exact state differences | No company rules and no past work |
| [STATE-Bench](https://github.com/microsoft/STATE-Bench) (MIT) | 450 tasks, with past runs supplied | State checks, plus an AI judge for a separate experience score | Official runs need a fixed GPT-5.4 customer and judge |
| [AFTER](https://huggingface.co/datasets/DavydenkoGr/AFTER), SkillsBench, SkillFlow | Skills | Test scripts | Files and code, not business tools |

**What the Context2Agent paper reports** ([arXiv 2611.40555](https://arxiv.org/html/2611.40555v1)): six AI models each built a support agent for the same airline in six designs, 1,866 graded tickets for each design.

- The graph design, linked wiki pages explored by shell commands, and written workflows finished within one percentage point of each other, at the top.
- Search over the raw documents came 13 points behind.
- When rules changed, designs using raw documents lost 11 to 13 points, and those with rules worked into a graph, wiki or workflow about 3 to 7.
- So organised rules came out ahead of raw documents behind a search index, and a graph did not beat linked pages or workflows overall. Finding 40 shows the gain from organising is much smaller when the agent can open the raw documents itself.
- The paper gives no table for the designs. Each combination was run once.

**What it leaves open**: whether the graph wins on some kinds of ticket, such as those needing several rules or recently changed ones, and how certain the tie is. The published runs hold pass or fail for each ticket and design, so this can be worked out without running an agent.

**Limits**: its graph links company rules. The graph the user has in mind also links goals, skills, tools and past work, which this does not test.

**Recommended first step, not yet decided**: download the published results (about 267 MB) and the tickets (about 55 MB), then compare the designs ticket by ticket, with the questions and the test fixed before looking at the results. Agent runs come later, and only if that shows a place where a graph helps.

## 40. On the published Context2Agent runs, a graph of company rules does not clearly beat plainer designs, even on tickets with several rules or a changed rule (2026-12-23, no agents run)

**Question**: does storing company rules as a graph help where links should matter most? The questions, groups and test were fixed in [c2a-plan.md](c2a-plan.md) before any result was downloaded. Script: `scripts/graph/c2a_compare.py`.

**Data**: 36 published runs, 6 AI models that build a support agent times 6 designs, 311 graded rows each. Every published score was reproduced from the rows, and all rows match the tickets.

**Planned test**: difference in points, graph minus the other design, each ticket counted once.

| Tickets | Compared with | Graph | Other | Difference (95% interval) | Result |
|---|---|---|---|---|---|
| Several rules | Wiki, shell commands | 37.7% | 41.5% | -3.4 (-8.9 to +2.0) | Not settled |
| Several rules | Written workflows | 37.7% | 37.9% | -2.0 (-8.5 to +4.3) | Not settled |
| Several rules | Wiki, search index | 37.7% | 32.9% | +5.2 (+0.9 to +9.4) | Not settled |
| Changed rule | Wiki, shell commands | 52.5% | 51.9% | +1.0 (-3.9 to +6.1) | Not settled |
| Changed rule | Written workflows | 52.5% | 53.3% | -0.1 (-5.7 to +5.4) | Not settled |
| Changed rule | Wiki, search index | 52.5% | 45.8% | +7.5 (+2.7 to +12.5) | Not settled: the same way for only 2 of 6 models |

The two leads over the wiki with a search index come from crashes. Gemini's agent for that design never started in four of the six stages, which fails 229 of its 311 rows. Without those rows the graph is 3.5 and 3.8 points behind, also not clear. Counting the 4 rows lost to test equipment as failures changes none of the six.

**Exploration, not planned in advance**

- **The model that builds the agent matters more than the design.** The gap between the graph and the shell-command wiki runs from 11 points behind (Sonnet 5.5) to 31 ahead (Gemini). The graph is behind for 5 of the 6 models, and Gemini alone brings the average level.
- **Organising the rules helped less than the paper's headline.** The headline 13-point gap is to raw documents behind a search index. Raw documents the agent could open with shell commands scored 53% against 56% for each of the three best designs, and none of those three is clearly ahead.
- **Opening files beat a search index on raw documents** by 9 points (+6.2 to +11.8), for 5 of 6 models. On the wiki the same gap is 3.6 points once crashes are left out, and it depends on the model.

**What it means for the registry**, by the rule fixed in the plan

- There is no case here for a graph database of company rules.
- The next thing to try is ordinary skills that name the tools and related skills they need.
- A hint worth testing: let the agent open a whole skill or document, not only read search snippets.

**Limits**

- Each agent was built once, so differences between designs are mixed with luck in the build.
- "Not settled" is not proof of a tie. A gain of up to about 6 points over the two best rivals is still possible.
- One airline, one support system, one agent model. It says nothing about finding tools, or about links to past work, skills and goals, which is the wider graph the user has in mind.

## 41. PAST-Bench does not suit the past-work question: ordinary search already finds the right history (2026-12-23, no agents run)

**Question**: can [PAST-Bench](https://github.com/Gen-Verse/PAST-Bench) fairly test whether linking past work to goals, skills and tools helps an agent? Read at commit `e0211224`, Apache 2.0. Nothing from it was run.

**What it is**: 26 separate families of office jobs, 204 episodes. An agent does some jobs, then gets 60 follow-ups in fresh sessions where the earlier work should help.

**Why it does not fit**

- **Little to find.** With all 62 earlier episodes in one pile, plain word search on the prompt puts the right family in the top 3 for 59 of the 60 follow-ups, and first for 50. With the sentences that hint at saved work removed, it is 56 and 50. This was a quick check, not planned in advance, and it counts any episode of the right family as found.
- **The prompts give it away.** 42 of the 60 follow-ups mention saved skills, prior work or history, often as an order to open them.
- **Little to connect.** Each family stands alone, with a handful of tools and no links to other families.
- **The score rewards the method, not only the result.** 58 of the 60 follow-ups have their score capped, usually at 0.25, when the agent does not use its own saved store in the expected way. An AI judge, which needs a paid key as shipped, gives part of the score.

**What it means**: not used. It asks whether an agent saves and reuses its own lessons, which is a different question. The public benchmarks checked so far either have no past work, or make it too easy to find for links to matter.

## 42. Published studies agree that graphs rarely improve finding tools; learning from past use and splitting the request do better (2026-12-23, reading only)

The user supplied a research summary. Four of its papers were checked against arXiv: the abstracts, and the full text of the second. The others were not checked. All are preprints.

- **[Kolluru 2026](https://arxiv.org/abs/2608.06196), 690 skills.** Swapping some search results for graph neighbours, at the same length, found the right skill 11.2 points less often. The graph's candidate links came from the same similarity search, so 98.6% joined skills that search already returned together, and 73% of the misses could not be reached through it.
- **[Zhang 2026](https://arxiv.org/abs/2610.41905), including all of ToolRet.** A graph built from tool definitions was the worst method on ToolRet's multi-tool questions: 17.8% of full sets in the top 10, against 30.3% for plain search. Search trained on past questions was best there (37.7%). On 257 MCP tools, that trained search found 58% of full sets in the top 16, the graph 24%, and splitting the request at most 36%.
- **[Graph-of-Skills 2026](https://arxiv.org/abs/2604.05333).** Reports gains from working back from a skill to its prerequisites. Following links forwards was worse than having no graph.
- **[ToolDerive 2026](https://arxiv.org/abs/2612.22756).** Agents shown the missing prerequisites chose one at most 20% of the time, and 77% when told to.

**How it fits our results**: we found the same. Per-tool actions hurt (findings 8 to 12), links drafted from descriptions added nothing (finding 20), and past use gave most of the gain (findings 11 and 28).

**What changes**: [toolret-plan.md](toolret-plan.md) now has a ceiling check before anything is built, a split-request setup, the same 10 places for every setup, and a graph that only adds to what search found.

## 43. ToolRet's past questions cover too little of the whole test, but where they exist, links from past use could help a lot (2026-12-23, steps 1 and 2 of the plan, practice questions only)

**Question**: can ToolRet's training questions teach memory, skills or a graph enough to test them, and what is the most a graph could add? The rules were fixed in [toolret-plan.md](toolret-plan.md) before the download. Scripts: `scripts/graph/toolret_data.py` and `toolret_ceiling.py`. No skill was written and no held-out question was searched.

**Data**: 44,453 tools (994 without a description, 2 without a name), 7,961 test questions, of which 3,559 need two or more tools. Of 203,897 different training questions, 201,999 were kept after removing repeats of the test. Every tool they name is in the test's tool list.

**Step 1, coverage: the stopping rule is met.** 28.6% of the multi-tool questions have two of their tools used together in training, below the one third required. Training questions come from only 3 of the 35 collections. Those three cover 65% of their own multi-tool questions (1,017 of 1,567), and the other 32 cover none.

**Step 2, the graph's best case: passed.** Multi-tool practice questions with every needed tool in the top 10:

| | All collections (700) | The three with training questions (294, not planned) |
|---|---|---|
| Improved tool search | 11.3% | 15.6% |
| Last 5 places given to tools used together with the first 5 | 15.0% | 25.9% |
| Perfect use of the links | 23.7% | 45.2% |

- Perfect use adds 12.4 full sets per 100 questions, above the 10 required.
- Only 11.6% of the links join tools that are already near neighbours by meaning. In Kolluru's graph it was 98.6% by a similar measure (finding 42). Links from past use carry something search does not have.
- Of the tools search missed, 9.7% are linked to one it found, or 29.2% in the three collections.
- The middle row needs no skills, no model and no extraction. It only counts which tools were used together.

**A check on the baseline**: 11.3% looked low next to the 30.3% a published study reports for plain search. Searching by meaning alone gives 11.4%, so the keyword step is not the cause, and it does not help here either. Adding ToolRet's written hint lifts one-tool questions from 42.0% to 58.7%, close to the study's 58% to 67%, but multi-tool questions only to 14.6%. The study may have used the hints, which was not confirmed. It also used larger embedding models.

**Limits**

- Training and test questions come from the same generators, which often drew on the same groups of tools. Real past work would cover less, so these gains are a best case.
- The baseline is weak here, which leaves more room for any method that learns.
- Practice questions only, with no significance test.

**What it means**: by the plan, the test on all of ToolRet stops at step 1. Narrowing it to the three collections would be a change made after seeing the coverage, so it needs the user's decision and has to be recorded as one.

## 44. A skills graph finds tools no better than a list of the same skills; memory does best, but only with settings that suit the registry (2026-12-23, final ToolRet test and MCP-Atlas check)

**Question**: what is the best way to use past work when finding tools: memory, a skills list, used-together counts, or a graph? The design, settings and conclusion rules were committed in [toolret-plan.md](toolret-plan.md) before any final question was searched.

**ToolRet**: 1,273 final questions needing two or more tools, 1,232 needing one, 44,451 tools, past work from 5,000 jobs. Questions with every needed tool in the top 10:

| Method | Two or more tools | New jobs only (1,040) | One tool |
|---|---|---|---|
| Improved tool search | 19.2% | 17.8% | 67.6% |
| Memory | **29.8%** | 20.0% | 68.8% |
| Skills list | 25.0% | 17.2% | 65.0% |
| Used-together counts | 22.2% | 16.1% | 65.0% |
| Skills graph | 24.0% | 17.2% | 64.9% |
| Memory, then skills list | 29.1% | 18.6% | 66.3% |
| Memory, then used-together counts | 29.0% | 18.5% | 67.0% |
| Memory, then skills graph | 28.0% | 18.0% | 66.2% |
| Memory at the registry's live settings | 23.2% | 14.9% | 59.1% |
| Request splitting | 22.6% | **23.0%** | not run |

**MCP-Atlas**: 250 test tasks on the benchmark's own 220 tools, same settings. Share of needed tools in the top 10: improved tool search 26.8%, memory 31.2%, skills list 39.8%, counts 31.8%, graph 41.2%, memory then skills list 41.0%, memory then counts 35.1%, memory then graph 42.7%, memory at live settings 59.0%, request splitting 29.8%.

**The seven planned comparisons** (points, 95% interval, verdict by the plan's rules):

| Comparison | ToolRet | MCP-Atlas |
|---|---|---|
| Graph against skills list | -0.9 (-1.9 to 0.0), practical tie | +1.4 (-0.6 to +3.4), not settled |
| Graph against counts | +1.9 (+0.3 to +3.5), not settled | +9.5 (+6.0 to +13.1), clear win |
| Memory against skills list | +4.8 (+3.1 to +6.4), clear win | -8.6 (-11.6 to -5.6), clear loss |
| Memory then counts, against memory | -0.8 (-1.8 to +0.2), practical tie | +3.9 (+2.0 to +5.9), clear win |
| Memory then skills list, against memory | -0.7 (-2.0 to +0.5), practical tie | +9.8 (+7.5 to +12.2), clear win |
| Memory then graph, against memory then skills list | -1.1 (-2.0 to -0.3), practical tie | +1.7 (-0.2 to +3.6), not settled |
| Memory then graph, against memory then counts | -1.0 (-2.2 to +0.2), practical tie | +7.6 (+4.5 to +10.7), clear win |

**The graph: conclusive, against.** On ToolRet it ties with the skills list, which is the better of the two simpler methods, and it does not clearly beat that list on MCP-Atlas. That meets the plan's rule for dropping it for finding tools. Bad links are not the reason: 98.8% were right on ToolRet and 94.8% on MCP-Atlas. It is also the slowest, at 79 ms a search against 0.5 ms for the list, though the walk is unoptimised Python.

**Adding a simpler method to memory: no gain on ToolRet**, so by the plan no agent test follows.

**Why memory won on one benchmark and lost on the other (exploration, not planned).** The settings came from ToolRet, where memory needs a match of 0.6. Few MCP-Atlas requests match that closely. `scripts/graph/atlas_past_explore.py` cuts the MCP-Atlas tasks into two halves and searches each with the settings that did best on the other. Every method that matches by meaning then chose 0.3, the loosest on offer:

| Method, settings from the other half | Needed tools in the top 10 |
|---|---|
| Memory, then skills list | 64.4% |
| Memory, then skills graph | 59.5% |
| Memory | 59.2% |
| Memory, then used-together counts | 57.1% |
| Skills list | 56.6% |
| Skills graph | 55.3% |
| Used-together counts | 33.0% |

- The graph still does not beat the list: -1.4 points alone (-3.8 to +1.0), and -4.9 behind memory (-6.8 to -3.1).
- Memory against the skills list is not settled: +2.5 (-1.7 to +6.7). The planned clear loss came from the settings.
- Adding the skills list to memory gains 5.2 points (+2.6 to +7.8). That fits earlier MCP-Atlas results, but ToolRet shows no such gain.

**The settings matter more than the method.** The registry's live settings (match of 0.3, 8 of the 10 places) are the best for memory on MCP-Atlas. On ToolRet they are harmful: against tool search alone, one-tool questions fall 8.5 points (-10.7 to -6.4) and new jobs fall 2.9 (-5.0 to -0.7). A strict match of 0.6 is safe on both, since memory never falls below tool search, but it gives up 27.8 points on MCP-Atlas. No fixed setting suits both.

**Also seen, with no claim**

- Most of memory's gain on ToolRet is on repeated jobs: 25.8% to 73.4%, over 233 questions. On new jobs it adds 2.2 points (+1.2 to +3.3).
- Request splitting is the best method on new jobs, 5.2 points over tool search (+2.8 to +7.6). It was not combined with memory, and on MCP-Atlas it added 2.9 points (+0.3 to +5.5).
- With 1,500 jobs memory reaches 22.4% and the graph 19.7%, so less past work does not favour the graph.
- Mistakes in a fifth of the past work barely change memory (29.9%). The skills list falls to 24.0% and the graph to 22.7%.

**Limits**

- ToolRet's past and final questions come from the same generators, so repeats are more common than they may be in real use.
- Memory learns from all 35,089 past questions, and each skill was written from at most five of them. That is how each would work in a registry, but it is not equal text.
- Memory here has no 500-record limit. The live registry's memory does.
- The MCP-Atlas tasks were used in earlier tests. The split-half figures are an exploration and need fresh tasks to confirm.
- This measures finding tools, not finishing tasks. It says nothing about a graph used for company rules or for planning.

**What it means**: drop the graph for finding tools. Keep memory on top of the improved tool search, and work next on how far to trust a match, for example giving memory more places only when the match is strong. Request splitting for new jobs is worth trying with it.

**Correction, 2026-12-23: the live registry lays its reply out differently.** This test gave every method the same 10 places, so memory and skills pushed out search results. That is fair for comparing methods with each other, and the result on the graph's links stands. It is not what an agent sees. By default a live search returns up to 6 tools, skills as separate entries with a name and description, and memory as a separate list of up to 8 tool names that replaces nothing. Rescoring the same questions in that layout (exploration): one-tool questions go from 61.7% to 66.0% with memory at the live settings, and new jobs from 13.1% to 20.4%. So the live settings do not make search worse, as the section on settings says they do. Their cost is 3 to 7 more tool names per reply on average. The other fixed-place figures above should not be read as live results.

## 45. A memory cut-off that follows the best match doubles full sets on repeated ToolRet jobs; on MCP-Atlas its gain comes from a longer list (2026-12-23, fixed before the run)

**Question**: can one memory rule do well on both benchmarks? The new rule uses only past jobs that score at least 70% as high as the best match. The live rule uses every past job scoring at least 0.3. Both list up to 8 tools, next to 6 from search, as the live registry replies. Design and decision rules: [memory-match-plan.md](memory-match-plan.md). Script: `scripts/graph/memory_match.py`.

**Data**: 3,000 ToolRet questions not used before, 1,000 in each group, with 34,089 past questions. MCP-Atlas with its halves swapped, so its 250 history tasks are the test. ToolRet columns are questions with every needed tool shown. MCP-Atlas is the share of needed tools shown. The average number of tools shown is in brackets.

| Method | ToolRet repeated | ToolRet new | ToolRet one tool | MCP-Atlas |
|---|---|---|---|---|
| Search alone | 7.0% (6.0) | 7.7% (6.0) | 58.9% (6.0) | 19.9% (6.0) |
| Memory, live rule | 40.9% (13.3) | 16.6% (13.3) | 66.8% (12.5) | 55.3% (10.2) |
| Memory, strict rule (0.6) | 73.1% (8.7) | 10.8% (7.4) | 60.8% (6.5) | 24.0% (6.2) |
| Memory, new rule | 81.4% (10.7) | 18.3% (12.7) | 67.5% (12.3) | 65.3% (12.6) |
| Memory, new rule, cut to the live rule's length | 81.4% (10.7) | 18.2% (12.6) | 67.2% (11.7) | 54.4% (10.0) |
| Request splitting | 11.9% (6.0) | 12.9% (6.0) | 44.4% (6.0) | 23.3% (6.0) |
| Request splitting, memory by the new rule | 82.1% (10.7) | 24.5% (12.8) | 60.1% (12.5) | 66.9% (12.5) |

**Planned comparisons** (points, 95% interval, verdict, Holm over all 12):

| Group | New rule against live | New rule against strict | Adding request splitting to the new rule |
|---|---|---|---|
| ToolRet repeated | +40.5 (+37.3 to +43.7), clear win | +8.3 (+5.9 to +10.7), clear win | +0.7 (-0.1 to +1.5), practical tie |
| ToolRet new | +1.7 (+0.3 to +3.1), not settled | +7.5 (+5.8 to +9.2), clear win | +6.2 (+4.0 to +8.4), clear win |
| ToolRet one tool | +0.7 (-0.3 to +1.7), practical tie | +6.7 (+5.2 to +8.3), clear win | -7.4 (-9.8 to -5.0), clear loss |
| MCP-Atlas | +10.0 (+6.7 to +13.4), clear win | +41.3 (+37.2 to +45.4), clear win | +1.6 (0.0 to +3.2), not settled |

**By the plan's rules**

- **The new rule is not fully adopted.** It clearly beats the live rule on both benchmarks and clearly loses nowhere. But it also had to score at least as well at the live rule's list length, and on MCP-Atlas it scores 0.9 points lower there (-2.9 to +1.1). That is a practical tie, not a pass. So the ToolRet win counts, and the MCP-Atlas win comes from showing 2.4 more tool names.
- **Request splitting is not added for every request.** It helps new jobs that need several tools, and harms requests that need one: the parts pull in tools the request did not need.

**Why the new rule helps on repeated jobs**: under the live rule the best match competes with many weak ones, and the tools they share fill the 8 places. Keeping only the close matches gives a shorter and better list, 10.7 tools instead of 13.3.

**Reported with no claim**

- **Mistakes in a fifth of the past work** change little: the new rule still leads by 40.0 points on repeated ToolRet jobs and 9.7 on MCP-Atlas.
- **Personal memory on MCP-Atlas**, 10 made-up people: 31.5% with the live rule and 45.7% with the new one. At equal length they tie (31.4%).
- **Context**: either rule adds about 40 to 100 tokens to a reply of 330 to 550, since it lists names only.
- **Memory by either rule clearly beats search alone in all four groups.** The live settings do not harm search in the live layout, which confirms the correction to finding 44.

**Limits**

- ToolRet's repeated questions come from the same generator as the past work, so real repeats will match less closely. The 40-point gain is a best case.
- The MCP-Atlas tasks were past work in earlier tests, so they are not fully fresh.
- Memory lists names without inputs, so an agent may need another search before a call. Whether more needed tools means more finished tasks is not tested.
- No 500-record limit was applied. The live registry has one.

**What it means**: the new rule is better or level everywhere at the same limit of 8 tools, and never clearly worse at equal length. Whether to put it in the memory branch is a judgement for the user, since one condition was missed. Request splitting should be left to the agent, for requests with several parts.

## 46. The new memory rule goes in with the lowest score kept at 0.3, because 0.2 brings wrong tools (2026-12-23, scored after finding 45)

**What happened**: the user chose to add finding 45's rule. Before the code was committed, it was replayed on our own test company, with separate callers and use cases written by agents (finding 74 on `feat/brain-phase2-personal-memory`). The version tested in finding 45 lets a past job count from a score of 0.2. On goals the caller had never done, it added 2.41 wrong tools per task instead of 0.38, and failed the rule set for that check.

**The version added** keeps the registry's lowest score of 0.3, and also asks for 70% of the best match. The questions of finding 45 were scored again with it. This is a second look at the same data, not a new test:

| | ToolRet repeated | ToolRet new | ToolRet one tool | MCP-Atlas |
|---|---|---|---|---|
| Live rule | 40.9% | 16.6% | 66.8% | 55.3% |
| New rule, lowest 0.2 (finding 45) | 81.4% | 18.3% | 67.5% | 65.3% |
| New rule, lowest 0.3 (added) | 81.4% | 18.0% | 67.4% | 55.5% |

- The gain on repeated ToolRet jobs stays at 40.5 points (+37.3 to +43.7). The other three groups are practical ties.
- MCP-Atlas's 10-point gain is gone. It came from the lower minimum, as finding 45's equal-length check suggested.
- On the test company, wrong tools on repeated goals fall from 0.88 to 0.72 per task and recall is level.

**What it means**: ToolRet and MCP-Atlas count needed tools and do not count wrong ones, so they made a looser rule look free. Any later change to memory should also be checked on new goals for wrong tools.

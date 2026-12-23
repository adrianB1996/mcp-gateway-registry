# Plan: what is the best way to use past work when finding tools, tested on ToolRet?

*Drafted 2026-12-23 and revised the same day after reading the papers in finding 42, then again after a review with the user, all before any data was downloaded. The download was approved on 2026-12-23. The details marked "set in step 1" are filled in and committed before any search is scored.*

## Question

Every setup starts from the improved tool search in PR 2228, which ranks each tool by its own text. The registry can also learn from past work. Is that best kept as memory, as a list of skills, or as skills connected in a graph? All three learn from the same past questions.

## Why ToolRet

- [ToolRet](https://github.com/mangopy/tool-retrieval-benchmark) has about 7,600 test questions, each with the tools it needs, over about 44,000 tools. Many questions need two or more tools.
- It has no servers. That no longer matters, because tool search now ranks tools and not servers.
- Its tools have descriptions, though quality varies. Up to 17% of the largest group (6,262 of 37,292) have a blank description somewhere, on the tool or on one of its inputs. Step 1 counts the tools affected.
- It publishes about 209,000 separate training questions that also list their tools. Skills can come from those, so nobody writes skills with the test in view.

## What is already known

A published study ([Zhang 2026](https://arxiv.org/abs/2610.41905)) ran a graph on ToolRet. On questions needing two or more tools, the share with every needed tool in the top 10 was:

| Method | Full set found |
|---|---|
| Search trained on past questions | 37.7% |
| Request split into parts by a model, then searched | 34.1% |
| Plain meaning-based search (bge) | 30.3% |
| Graph linking tools by their inputs and outputs | 17.8% |

That graph was built from tool definitions alone. This plan tests a different one, whose links come from skills based on real past use. The table still sets expectations: past use and splitting the request helped, and a graph did not.

## Where the skills come from

1. Remove every training question that repeats or nearly repeats a test question: the same words after dropping case and punctuation, or a similarity of 0.95 or more on the registry's embedding model.
2. Group the remaining training questions that used the same two or more tools together.
3. Pick groups at random with a fixed seed, never by looking at the test questions.
4. A local model writes one ordinary skill per group from its training questions and tools: when to use it, the steps, and the tools each step uses. It never sees a test question.

**Coverage is partial on purpose.** Skills are added at three levels: none, some and more. The two sizes are set in step 1. Results are split into test questions whose tools appear in a skill and those whose tools do not. The second group shows whether skills do harm, as they did in finding 20.

## Building the graph

A local model reads only the skill text and the tool list, as it would in a real registry. It extracts which tools a skill uses, which tool follows which, and which skills lead to other skills. The links are checked against the tools each skill was written from, and that accuracy is reported. The builder, loader and scoring from the earlier graph work are reused with their weights unchanged.

## What is compared

| Setup | What it uses |
|---|---|
| Improved tool search | Tool text only |
| Improved tool search on a split request | A local model splits the request into parts first, once per question |
| Improved tool search with skills as a list | The same skills; the best skill's tools come first |
| Improved tool search, then the graph | The same skills, connected. Search finds the main tools, and the graph only adds tools linked to them |
| Improved tool search with the registry's memory | The training questions behind those skills, as past work |
| Memory first, the skills list behind it | Both; the best method in the live test (finding 14) |
| Memory first, the graph behind it | Both; the best method in the offline test (finding 21) |

Every setup returns exactly 10 tools, so a tool the graph adds takes a place from another. All use the registry's own embedding model. The improved search already combines meaning and keywords. A reranking model is left out of this round, since it would be a further download and would help every setup. The original server-level search is left out: it ranks servers, and ToolRet has none. Its comparison stays on MCP-Atlas.

## Test

- **Main measure**: the share of questions with every needed tool in the top 10, on questions that need two or more tools. Also reported: the share of needed tools in the top 5 and top 10, and one-tool questions.
- **Question text only.** ToolRet also ships a written hint per question. It was generated from the question and its tools, so it gives answers away and is not used.
- **Practice and test**: a fixed 20% of the questions are for checking the code. The other 80% are scored once.
- **Planned comparisons**, four in all: memory against the skills list; the graph against the skills list; memory with skills against memory alone; memory with the graph against memory with skills.
- **Repeated and new jobs**: reported apart, since memory did best on repeats before (finding 13). A question is a repeat when a training question shares at least 0.8 of its tools, as in finding 13. Otherwise it is new.
- **Messy past work**: every setup that learns is also run with one tool swapped for a similar wrong one in 20% of the past questions, because real memory learns from agents that make mistakes.
- **Speed**: time per search, and time to set each method up.
- **Clear win**: the 95% bootstrap interval excludes zero, the sign-flip test agrees after Holm correction, and the gain is at least 3 points. With this many questions, tiny gains would otherwise count.

## Steps and stopping points

1. **Data check.** Count descriptions, questions needing several tools, and how many test tools also appear in training questions. Stop if fewer than a third of the multi-tool questions have two of their tools used together in training, because skills could not cover enough of the test.
2. **Ceiling check, before any skill is written.** Link tools that were used together in the training questions. That is the most any graph built from those skills could know. On the practice questions, measure:
   - how many links only join tools that search already returns together;
   - how many tools search missed are linked to one it found;
   - how many more full sets a perfect use of the links would give within 10 places. Perfect use means swapping wrong tools in the top 10 for any needed tool linked to one of the ten.

   Also reported, with no rule attached: how many tools each found tool is linked to, and what happens when the last 5 places simply go to the tools most often used with the first 5.

   Stop if perfect use gives fewer than 10 more full sets per 100 multi-tool questions. A real graph would get only part of that. If it stops here, the graph setups are dropped and the rest of the test goes on.
3. **Skills and graph check.** Stop and fix the builder if it gets fewer than 90% of skill-to-tool links right.
4. **Search test**, all setups. No agents are needed.
5. **Second check.** Rerun the winner on MCP-Atlas, which has real servers.
6. **Agent test**, only if a method clearly wins, and with a separate plan.

## What each result means

- **Memory, or memory with skills, wins**: improve the registry's memory and drop the graph.
- **The skills list wins, or ties with the graph**: skills that name their tools are enough, with no graph.
- **The graph wins**: test it with agents before building anything.

## Limits

- ToolRet has no users, so memory here is shared by everyone, which is its best case. On MCP-Atlas, personal memory found about half as many needed tools (finding 21).
- ToolRet does not say which tool must come before which. Graphs are reported to help most by working back from a tool to what it needs first, and that cannot be tested here. AppWorld has published labels for it, and would be the place to try.
- The published result that a full set nearly always meant success (21 of 21, against 2 of 39 without one) came from an agent given a fixed list. Our agents can search again, and passed most AppWorld tasks that way (findings 33 and 34). So a better first search may matter less than that figure suggests.
- ToolRet measures finding tools, not finishing tasks. Better search did not lead to clearly more finished tasks in finding 27.
- Training and test questions come from the same source collections, so skills and memory both learn which of several similar tools ToolRet counts as right. That helps every setup that uses them, so their lead over tool search alone will look larger than in practice. The planned comparisons are less affected, since every side learns from the same questions.
- ToolRet marks only its listed tools as right, although similar tools might also do the job.
- The dataset pages state no licence. Its data, and the skills written from it, stay in the git-ignored scratchpad, and only question ids and totals are committed.

## Result of steps 1 and 2, 2026-12-23

- **Step 1: stopped.** Coverage is 28.6% of multi-tool questions, under the one third required.
- **Step 2: passed.** Perfect use of the links adds 12.4 full sets per 100 multi-tool practice questions, over the 10 required.

No held-out question has been searched. Going on would mean narrowing the test to the three collections with training questions, which is for the user to decide. Details: finding 43.

## Final test, fixed 2026-12-23 before any final question is searched

The user chose to go on with the full version. **This is a change made after seeing the coverage**: the test now covers only `toolbench`, `apigen` and `toolACE`, the collections that have past questions. Where this section differs from the text above, this section counts.

**Questions**: 1,273 final questions that need two or more tools, and 1,232 that need one. The practice questions (294 and 301) are used only to choose settings.

**Past work**: a job is a set of two or more tools that at least three past questions used together. There are 15,261. They are put in a fixed random order (seed 20261223) and the first 5,000 are the team's past work. The first 1,500 are the smaller level. Every method learns only from those jobs and the past questions behind them. On practice questions, 30% have two of their tools in one of the 5,000 jobs, and 10% in one of the 1,500.

**Skills**: `scripts/graph/past_skills.py` writes one skill per job with `gemma4:12b`. A second pass sees only the finished skill text and lists the tools it names, its inputs and its outputs. The graph is built from that second pass alone. A tool name shared by several tools goes to the one closest in meaning to the skill.

| Method | How its tools are chosen |
|---|---|
| Improved tool search | PR 2228's ranking code, unchanged |
| Request splitting | `gemma4:12b` splits the request, each part is searched, and the results are taken in turn. Multi-tool questions only |
| Memory | The registry's own `worked_before` scoring, over all past questions, without the 500-record cap |
| Skills list | The skills closest in meaning, in order, each giving its tools |
| Used-together counts | The first search results are kept, and the tools most often used with them come next. No model |
| Skills graph | A graph walk (personalized PageRank, constants as before) from the top 5 search results and top 5 skills. Links: skill to tool, tool to next tool, and skill to skill when one's output is another's input and 10 or fewer skills share that label |
| Memory, then each of the last three | Memory's tools first, then the other method's list |

**Settings**: each learning method may fill 3, 5 or 8 of the 10 places, and needs a minimum match of 0.3 to 0.7 in steps of 0.1 (for counts: used together at least 1, 2, 3, 5 or 10 times). Each method's pair is chosen on all practice questions by the share with every needed tool in the top 10. The final questions are then scored once. Memory is also reported at the registry's live settings (8 places, 0.3).

**Details settled before scoring**

- Every method fills its places the same way: the first search results stay, then come the method's own tools that are not already there, then further search results. Memory at its live settings follows the registry instead: its 8 tools first, then the search results.
- The counts and the graph walk both start from the top 5 search results. The skills list and the graph use the same 5 or more nearest skills, under the same minimum match, and the same tools read from the skill text. The graph walk starts from its 5 nearest skills at most.
- Walk starting points are weighted by rank (1, 1/2, 1/3 and so on). Skill and tool are linked both ways, and the other two links run one way.
- Where memory is combined with another method, each keeps the minimum match chosen for it alone. Only the places are chosen: 3 or 5 for memory with 3 or 5 for the other.
- When two settings tie on the practice questions, the one with fewer places wins, then the one with the higher minimum.

**Main measure**: the share of the 1,273 multi-tool final questions with every needed tool in the top 10, at 5,000 jobs.

**Planned comparisons**, with Holm correction over all seven:

1. Skills graph against the skills list.
2. Skills graph against used-together counts.
3. Memory against the skills list.
4. Memory with counts against memory.
5. Memory with the skills list against memory.
6. Memory with the graph against memory with the skills list.
7. Memory with the graph against memory with counts.

**Clear win**: as above, with a gain of at least 3 points. **Practical tie**: the whole 95% interval lies within 3 points either way. Anything else is not settled.

**Also reported, with no claim**: every method against improved tool search; one-tool questions; questions the past work covers and does not cover; repeated and new jobs; 1,500 jobs; messy past work (one tool swapped for its nearest neighbour in 20% of past questions and 20% of skills); time per search.

## MCP-Atlas check

The same code and the settings chosen on ToolRet, with no tuning. Past work is the 250 history tasks, with skills written by the same script and none by hand. The test is the 250 test tasks on the benchmark's own 220 tools, with no filler or look-alike tools added, searched with the whole request. The measure is the share of needed tools in the top 10, since full sets are rare there. The same seven comparisons are made, with a clear win at 3 points or more. These tasks have been used for earlier tests, so this is a check on a second benchmark and not a fresh test.

Corrected 2026-12-23, before anything was scored: this check was first written for the 5,011-tool registry, of which 4,791 tools are filler or look-alikes from outside the benchmark. The user had asked for benchmark tools only. The figures here therefore cannot be compared with earlier MCP-Atlas findings, which used the larger registry.

## What will count as conclusive

- **For the graph**: it clearly beats both the skills list and the counts, alone or behind memory, on ToolRet, and the difference points the same way on MCP-Atlas. An agent test follows, with its own plan.
- **Against the graph**: it is a practical tie with, or clearly worse than, the better of the two simpler methods on ToolRet, and does not clearly win on MCP-Atlas. The graph is then dropped for finding tools.
- **For a simpler method**: it clearly beats memory alone when added to it on ToolRet, and the difference points the same way on MCP-Atlas. An agent test follows if it changes what the registry would ship.
- **Otherwise**: reported as not settled, with what would settle it.

## Skills, links and settings, recorded 2026-12-23 before any final question is searched

- **Skills**: 4,949 of the 5,000 jobs got one, and 207 of the 218 MCP-Atlas jobs. The rest got none, because the model left out a tool in all three attempts.
- **Links**: 98.8% of 12,138 skill-to-tool links are right, over the 90% required.
- **Settings** chosen on the 595 practice questions, where improved tool search alone finds every needed tool for 44.7%:

| Method | Minimum match | Places | Practice, every needed tool in the top 10 |
|---|---|---|---|
| Memory | 0.6 | 8 | 50.8% |
| Skills list | 0.4 | 3 | 49.4% |
| Used-together counts | 3 times | 5 | 45.9% |
| Skills graph | 0.4 | 3 | 48.9% |
| Memory, then skills list | as above | 5 and 3 | 51.3% |
| Memory, then used-together counts | as above | 5 and 3 | 49.9% |
| Memory, then skills graph | as above | 3 and 3 | 51.1% |

These are the scores the settings were picked on, for one-tool and multi-tool questions together, so they say nothing yet about which method is best.

## Result, 2026-12-23

- **The graph is dropped for finding tools.** It ties with the skills list on ToolRet and does not clearly beat it on MCP-Atlas. It does clearly beat the used-together counts on MCP-Atlas. The rule is read against the better of the two simpler methods, which on both benchmarks is the skills list.
- **No agent test.** Adding the skills list or the counts to memory is a practical tie with memory alone on ToolRet.
- **Memory is the best single method on ToolRet**, but its settings do not carry over: a strict match suits ToolRet and a loose one suits MCP-Atlas.

Details, and an unplanned look at the settings: finding 44.

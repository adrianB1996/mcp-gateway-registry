# Plan: does a graph built from skills improve tool search on ToolRet?

*Drafted 2026-12-23. Not started: it needs a download approved first. The details marked "set in step 1" are filled in and committed before any search is scored.*

## Question

Every setup starts from the improved tool search in PR 2228, which ranks each tool by its own text. When the registry also holds skills that name their tools, does connecting them in a graph find more of the needed tools than showing the same skills as a list?

## Why ToolRet

- [ToolRet](https://github.com/mangopy/tool-retrieval-benchmark) has about 7,600 test questions, each with the tools it needs, over about 44,000 tools. Many questions need two or more tools.
- It has no servers. That no longer matters, because tool search now ranks tools and not servers.
- Its tools have descriptions, though quality varies. Up to 17% of the largest group (6,262 of 37,292) have a blank description somewhere, on the tool or on one of its inputs. Step 1 counts the tools affected.
- It publishes about 209,000 separate training questions that also list their tools. Skills can come from those, so nobody writes skills with the test in view.

## Where the skills come from

1. Remove every training question that repeats or nearly repeats a test question.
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
| Improved tool search with skills as a list | The same skills; the best skill's tools come first |
| Graph search | The same skills, connected |
| Improved tool search with the registry's memory | The training questions behind those skills, as past work |
| Memory first, graph search behind it | Both; the best earlier method (finding 21) |

All use the registry's own embedding model. The original server-level search is left out: it ranks servers, and ToolRet has none. Its comparison stays on MCP-Atlas.

## Test

- **Main measure**: the share of questions with every needed tool in the top 10, on questions that need two or more tools. Also reported: the share of needed tools in the top 5 and top 10, and one-tool questions.
- **Question text only.** ToolRet also ships a written hint per question. It was generated from the question and its tools, so it gives answers away and is not used.
- **Practice and test**: a fixed 20% of the questions are for checking the code. The other 80% are scored once.
- **Main comparison**: graph search against the same skills as a list. Second: memory with graph search behind it against memory alone.
- **Clear win**: the 95% bootstrap interval excludes zero, the sign-flip test agrees after Holm correction, and the gain is at least 3 points. With this many questions, tiny gains would otherwise count.

## Steps and stopping points

1. **Data check.** Count descriptions, questions needing several tools, and how many test tools also appear in training questions. Stop if fewer than a third of the multi-tool questions have two of their tools used together in training, because skills could not cover enough of the test.
2. **Skills and graph check.** Stop and fix the builder if it gets fewer than 90% of skill-to-tool links right.
3. **Search test**, all setups. No agents are needed.
4. **Agent test**, only if the graph clearly wins, and with a separate plan.

## What each result means

- **Graph beats the list**: worth an agent test, then a design for the registry.
- **No clear difference**: skills that name their tools are enough, with no graph.
- **Memory beats both**: past work matters more than skills, and that is the next thing to improve.

## Limits

- ToolRet measures finding tools, not finishing tasks. Better search did not lead to clearly more finished tasks in finding 27.
- Training and test questions come from the same source collections, so skills and memory both learn which of several similar tools ToolRet counts as right. That helps every setup that uses them, so their lead over tool search alone will look larger than in practice. The main comparison is not affected, since both sides use the same skills.
- ToolRet marks only its listed tools as right, although similar tools might also do the job.
- The dataset pages state no licence. Its data, and the skills written from it, stay in the git-ignored scratchpad, and only question ids and totals are committed.

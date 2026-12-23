# Plan: how far should the registry trust a memory match?

*Written 2026-12-23, before any of the questions below is searched. It follows finding 44.*

## Question

Memory was the best way to use past work on ToolRet, but no fixed cut-off suited both benchmarks. A loose one is best on MCP-Atlas, and a strict one is best on ToolRet when memory and search share 10 places. Can one rule, with one setting, do well on both? And does splitting the request help on the jobs memory has not seen?

## What the agent sees

*Corrected 2026-12-23, before anything was run. The first version made memory and search share 10 places. The live registry does not work that way.*

With the default settings, one search returns:

- up to 6 tools, with their descriptions and inputs;
- servers, skills, agents and other entries, each skill as a name and description only;
- memory as a separate list, `worked_before`, of up to 8 tools by name. It replaces nothing.

This test copies that: 6 tools from search, then memory's list added to them. A tool counts as found if it is in either. The number of tools shown is reported next to every score, because a longer list finds more by itself.

## The idea

Today memory uses every past job that scores at least 0.3. The new rule asks how a past job compares with the best match for this request:

> Use only past jobs that score at least 70% as high as the best match, and never below 0.2. Still return at most 8 tools.

One close match is then not drowned out by many weak ones. The cut-off moves with the request, so it needs no tuning for each registry. It is the only change.

## Why this number

It was chosen on questions already used in finding 44, so this table is exploration and proves nothing by itself. ToolRet columns are questions with every needed tool shown. MCP-Atlas columns are the share of needed tools shown.

| Method | ToolRet repeated | ToolRet new | ToolRet one tool | MCP-Atlas repeated | MCP-Atlas new | Tools shown, range of the five averages |
|---|---|---|---|---|---|---|
| Search alone | 18.5% | 13.1% | 61.7% | 17.6% | 25.7% | 6 |
| Memory, live rule (0.3) | 65.2% | 20.4% | 66.0% | 68.5% | 44.5% | 8.7 to 13.0 |
| Memory, strict (0.6) | 71.2% | 16.3% | 64.2% | 26.9% | 25.7% | 6.0 to 8.5 |
| Memory, 70% of the best match | 85.8% | 21.9% | 67.1% | 81.8% | 57.4% | 10.6 to 12.9 |
| The same, with request splitting | 84.5% | 25.4% | 67.1% (not split) | 82.1% | 60.4% | 10.9 to 12.9 |

Cut-offs of 60%, 70%, 80% and 90% were tried, and 70% has the highest average over the five columns. **It is now fixed.**

## Questions not used before

- **ToolRet**: 3,000 training questions, drawn at random with seed 20261224. 1,000 repeat a past job, 1,000 are new jobs needing two or more tools, and 1,000 need one tool. Repeated and new are defined as in finding 44. There are plenty to draw from: 108,852 new and 43,300 one-tool questions outside the past work.
- **Past work on ToolRet**: the same 5,000 jobs. The repeated questions are taken out of it first, at most one per job, so every job keeps at least two past questions. A question is not drawn if its wording is nearly the same as one left in the past work (similarity of 0.95 or more, the limit used before).
- **MCP-Atlas**: the two halves change places. The 250 test tasks become the past work and the 250 history tasks become the test, on the benchmark's own 220 tools. These tasks have been past work before but never the test here. This is a weaker check than fresh tasks, because the two halves come from the same benchmark.

## Methods

1. Improved tool search, 6 tools
2. Search, plus memory by the live rule (0.3, up to 8 tools)
3. Search, plus memory by a strict rule (0.6, up to 8 tools)
4. Search, plus memory by the new rule (70% of the best match, up to 8 tools)
5. Request splitting, its merged results cut to 6 tools
6. Request splitting, plus memory by the new rule

`gemma4:12b` splits the requests, as before. One-tool questions are split too, since a registry cannot know how many tools a request needs. No skills and no graph take part.

## Planned comparisons

Each is made on four groups: ToolRet repeated, ToolRet new, ToolRet one tool, and MCP-Atlas. That is 12 tests, with Holm correction over all of them.

1. The new rule against the live rule
2. The new rule against the strict rule
3. The new rule with request splitting against the new rule alone

A clear win or loss means the 95% bootstrap interval excludes zero, the sign-flip test agrees after correction, and the gap is at least 3 points.

## What each result means

- **Adopt the new rule** if it clearly beats the live rule in at least one ToolRet group and on MCP-Atlas, and has no clear loss to it anywhere. The gain must also not come only from a longer list: with its list cut, question by question, to the number of tools the live rule showed, the new rule must still score at least as well as the live rule in the groups it won.
- **If it wins on ToolRet only**, it is a reasonable default for large registries, and the live rule stays for small ones. That would be reported as not settled, because two benchmarks cannot show where the line is.
- **Add request splitting** if it clearly wins on ToolRet's new jobs and has no clear loss in the other three groups.
- **Otherwise** the live rule stays, and the write-up says so.

If the rule is adopted, the change is a few lines in the registry's memory code on our memory branch. It is not part of the open tool search pull request.

## Also reported, with no claim

- **Messy past work**: one tool swapped for a similar wrong one in a fifth of the past jobs. This matters more for the new rule, because it leans on fewer past jobs. If it no longer beats the live rule here, that is stated next to the result.
- **Context used**: the average number of tools shown, and the size of each reply. Memory's tools are names only, so they are small.
- **Personal memory**, on MCP-Atlas only: past work and test tasks are split over 10 made-up people, as in finding 21, and each task recalls only its own person's past work. ToolRet has no people to split. Added 2026-12-23 before the run, at the user's go-ahead.
- Every method against search alone.

## Limits

- The numbers were chosen on the same two benchmarks they are tested on, though on different questions.
- ToolRet's training questions come from the same generators as its past work. Real requests will vary more.
- Skills are left out. In the live reply the agent sees a skill's name and description and has to open it to learn its tools. Whether agents do that needs an agent test.
- Memory's list gives names without inputs, so an agent may need another search before it can call one.
- Memory here is shared by everyone and has no 500-record limit. The live registry has one.
- This measures finding tools. Better search did not lead to clearly more finished tasks before (finding 27), so any agent test needs its own plan.

## Result, 2026-12-23

- **The new rule clearly beats the live rule on both benchmarks and clearly loses nowhere, but misses one condition.** Cut to the live rule's list length, it is 0.9 points below it on MCP-Atlas, a practical tie where the plan asked for at least level. The result is therefore a win on ToolRet and not settled on MCP-Atlas. Using it is left to the user.
- **Request splitting is not added for every request.** It clearly wins on new jobs and clearly loses on one-tool questions.

Details: finding 45.

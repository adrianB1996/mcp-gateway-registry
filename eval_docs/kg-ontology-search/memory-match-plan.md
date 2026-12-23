# Plan: how far should the registry trust a memory match?

*Written 2026-12-23, before any of the questions below is searched. It follows finding 44.*

## Question

Memory was the best way to use past work on ToolRet, but no fixed cut-off suited both benchmarks. A loose one is best on MCP-Atlas and harms new jobs and one-tool questions on ToolRet. A strict one does the reverse. Can one rule, with one setting, do well on both? And does splitting the request help on the jobs memory has not seen?

## The idea

Today memory uses every past job that scores at least 0.3, and gives its tools 8 of the 10 places. The new rule asks how a past job compares with the best match for this request:

> Use only past jobs that score at least 80% as high as the best match, and never below 0.2. Give their tools 5 of the 10 places.

One close match is then not drowned out by many weak ones. The cut-off moves with the request, so it needs no tuning for each registry.

## Why these numbers

They were chosen on questions already used in finding 44, so this table is exploration and proves nothing by itself. ToolRet columns are questions with every needed tool in the top 10. MCP-Atlas columns are the share of needed tools in the top 10.

| Method | ToolRet repeated | ToolRet new | ToolRet one tool | MCP-Atlas repeated | MCP-Atlas new |
|---|---|---|---|---|---|
| Improved tool search | 25.8% | 17.8% | 67.6% | 22.7% | 30.9% |
| Memory, live settings (0.3, 8 places) | 60.5% | 14.5% | 58.3% | 70.7% | 47.8% |
| Memory, strict (0.6, 8 places) | 73.4% | 20.0% | 68.8% | 31.5% | 30.9% |
| Memory, 80% of the best match, 5 places | 84.1% | 19.7% | 65.5% | 72.8% | 51.2% |
| The same, with request splitting | 82.0% | 23.3% | not run | 73.1% | 53.4% |

Cut-offs of 60%, 70%, 80% and 90% were tried with 3, 5 and 8 places. The pair kept has the highest average over the five columns among those that never fall more than 3 points below tool search. **Both numbers are now fixed.**

The live row differs slightly from finding 44's on ToolRet, because here the first search results come before memory's tools.

## Questions not used before

- **ToolRet**: 3,000 training questions, drawn at random with seed 20261224. 1,000 repeat a past job, 1,000 are new jobs needing two or more tools, and 1,000 need one tool. Repeated and new are defined as in finding 44. There are plenty to draw from: 108,852 new and 43,300 one-tool questions outside the past work.
- **Past work on ToolRet**: the same 5,000 jobs. The repeated questions are taken out of it first, at most one per job, so every job keeps at least two past questions. A question is not drawn if its wording is nearly the same as one left in the past work (similarity of 0.95 or more, the limit used before).
- **MCP-Atlas**: the two halves change places. The 250 test tasks become the past work and the 250 history tasks become the test, on the benchmark's own 220 tools. These tasks have been past work before but never the test here. This is a weaker check than fresh tasks, because the two halves come from the same benchmark.

## Methods

1. Improved tool search
2. Memory at the live settings, placed as the registry does
3. Memory, strict (0.6, 8 places)
4. Memory, 80% of the best match, 5 places
5. Request splitting
6. Request splitting, with memory as in 4 taking 5 places

`gemma4:12b` splits the requests, as before. One-tool questions are split too, since a registry cannot know how many tools a request needs. No skills and no graph take part.

## Planned comparisons

Each is made on four groups: ToolRet repeated, ToolRet new, ToolRet one tool, and MCP-Atlas. That is 12 tests, with Holm correction over all of them.

1. The new rule against the live settings
2. The new rule against the strict setting
3. The new rule with request splitting against the new rule alone

A clear win or loss means the 95% bootstrap interval excludes zero, the sign-flip test agrees after correction, and the gap is at least 3 points.

## What each result means

- **Adopt the new rule** if it clearly beats the live settings in at least one ToolRet group and on MCP-Atlas, and has no clear loss to them anywhere. It must also not be clearly worse than tool search alone, by 3 points or more, on new jobs or one-tool questions.
- **If it wins on ToolRet only**, it is a reasonable default for large registries, and the live settings stay for small ones. That would be reported as not settled, because two benchmarks cannot show where the line is.
- **Add request splitting** if it clearly wins on ToolRet's new jobs and has no clear loss in the other three groups.
- **Otherwise** the live settings stay, and the write-up says so.

If the rule is adopted, the change is a few lines in the registry's memory code on our memory branch. It is not part of the open tool search pull request.

## Also reported, with no claim

- **Messy past work**: one tool swapped for a similar wrong one in a fifth of the past jobs. This matters more for the new rule, because it leans on fewer past jobs. If it no longer beats the live settings here, that is stated next to the result.
- **Context used**: the average size of the 10 tool definitions each method returns. Every method returns 10 tools, so a large difference is not expected.
- Every method against tool search, and time per search.

## Limits

- The numbers were chosen on the same two benchmarks they are tested on, though on different questions.
- ToolRet's training questions come from the same generators as its past work. Real requests will vary more.
- Memory here is shared by everyone and has no 500-record limit. The live registry has one.
- This measures finding tools. Better search did not lead to clearly more finished tasks before (finding 27), so any agent test needs its own plan.

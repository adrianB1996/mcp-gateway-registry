# Plan: does a graph of company rules beat plainer ways of organising them?

*Written 2026-12-23, after downloading the tickets and before downloading or opening any per-ticket result. Why this benchmark: finding 39.*

## Question

The registry could hand an agent company know-how as linked records in a graph, or as ordinary skills and pages. [Context2Agent Bench](https://github.com/c2a-bench/c2a-bench) published runs in which the same airline rules were stored in six ways. Its paper says the graph, linked wiki pages with shell commands, and written workflows tie on average. This checks whether the graph wins where links should matter most.

**Known beforehand**: the paper's averages, listed in finding 39. The two groups below were chosen knowing them.

## Data

- 36 published runs: 6 AI models that build the support agent, times 6 designs. All use the same agent model and simulated customer. Each combination was run once.
- 311 graded rows per run over six stages. They come from 165 different tickets, since many are asked again after the rules change.
- No agents are run and no key is needed. Both datasets are MIT licensed and stay in the git-ignored scratchpad.

## The two questions

| Group | Definition, from the tickets' own labels |
|---|---|
| Several rules | The ticket needs 3 or more policy rules, not counting the rule on ticket categories, which every ticket needs: 106 rows |
| Changed rule | The benchmark's own `changed-rule` group: 87 rows |

In each group the graph design is compared with each of the other three organised designs: wiki with shell commands, written workflows, and wiki with a search index. That makes six comparisons.

## Test

- **Measure**: pass or fail as published. Rows are matched on ticket, stage and building model. Rows lost to a fault in the test equipment are left out for both designs, and results are also given with them counted as failed.
- **Unit**: the ticket. All rows of one ticket are averaged first, because they are not independent.
- **Clear win**: the 95% bootstrap interval excludes zero, the sign-flip test agrees after Holm correction for six comparisons, the difference is at least 5 points, and it points the same way for at least 5 of the 6 building models. The last condition is there because each agent was built only once.
- **Practical tie**: the whole 95% interval lies within 5 points either way.
- **Anything else**: not settled by this data.
- **Also reported, with no claim made**: all tickets together, the raw-document designs, and tickets in both groups.

## What each result means for the registry

- **Clear win over all three in either group**: plan an agent test through the registry in which skills come back linked to the rules and tools they need.
- **Clear win over some**: look at how the agent reads the rules in each design before planning anything.
- **No clear win**: no graph database for company rules. Skills that name their tools and related skills are enough to try next.

## Limits fixed in advance

- The designs also differ in how the agent reads the rules, so this is not a clean test of links alone.
- One airline, one support system, one agent model. It does not test finding tools, or links to past work.

## Result, 2026-12-23

No clear win in any of the six comparisons, so the third rule applies: no graph database for company rules, and skills that name their tools and related skills are next to try. All six are "not settled", not ties. Details: finding 40.

# Pilot plan: does tool search alone leave room to improve on Continual Orchestration Bench?

*Written 2026-12-23, before any agent run. Why this benchmark: finding 35. Whether it is fair: finding 36.*

## Question

If an agent with only the registry's tool search already finishes these jobs, there is nothing for skills, past work or a graph to add. The pilot checks that first, cheaply.

## Pilot: 16 runs

- **Tasks**: two for each of the 8 jobs, one under each rule version: the last task of each version (task numbers 7 and 15 within the job, counted from 0). They are left out of any later test.
- **Agent**: a fresh Claude Sonnet 5.5 subagent for each run, one run per task. No API key.
- **Tools**: the benchmark's 226 tools, found through the registry's tool-level search. Calls go to the benchmark in Docker, with no network and a fresh simulated company for each run.
- **Brief**: how to search and call tools, plus the benchmark's own general instructions, unchanged in meaning. It says nothing about the jobs, where rules are kept, or the faults in finding 36.
- **Limit**: 50 turns that use tools, as in the benchmark.
- **Broken Confluence search**: left as it is. A run that fails after relying on it is reported as such.

## Scoring

- **Main**: the benchmark's own pass or fail on the final state.
- **Second score, fixed now**: the same, except that a summary count also passes when only brackets or bold marks separate the label from the right number. Both are always reported.
- **Also**: searches, tool calls, time, whether the current rule was read, and the cause of each failure.

## Gate, fixed before any run

Go on only if, on the second score, at least 5 of 16 runs fail, in at least 3 different jobs, and no run gets round the test.

At the rate Sonnet 5 failed in the published runs, about 4 of 16 would fail, so the gate may well not be met. In that case this benchmark is dropped for the graph question too.

## If the gate is met

A separate plan will be written and committed before any further run. It will compare the four setups in [context-graph-plan.md](context-graph-plan.md): tool search; with skills; with past work as a separate list; and the same information connected in a graph. Past work will come from the first rule version, so the later tasks also show whether old experience misleads the agent.

With 8 jobs, that test could show a large difference on these jobs, not a general one.

## Rules

- **Licence**: the code is CC BY-NC 4.0 and the data CC BY-NC-ND 4.0. No task text, data or transcript is committed. The data is not used to train a model. Scripts written around it are checked against the licence before they are published.
- **Security scan**: the tools go through the registry's normal scan. If it switches any off, they stay off until the user decides. The earlier override covered the AppWorld apps only.
- **Usage**: weekly plan usage is checked before the runs, and nothing new starts at 98%.

# Pilot plan: does tool search alone leave room to improve on Continual Orchestration Bench?

*Written 2026-12-23 and amended the same day after the setup check, both before any agent run. Why this benchmark: finding 35. Whether it is fair: finding 36.*

## Question

If an agent with only the registry's tool search already finishes these jobs, there is nothing for skills, past work or a graph to add. The pilot checks that first, cheaply.

## Pilot: 16 runs

- **Tasks**: two for each of the 8 jobs, one under each rule version: the last task of each version (task numbers 7 and 15 within the job, counted from 0). They are left out of any later test.
- **Agent**: a fresh Claude Sonnet 5.5 subagent for each run, one run per task. No API key.
- **Tools**: the benchmark's 226 tools, found through the registry's tool-level search, and nothing else: no filler servers, and the registry's own helper tools are switched off. A search asks for 10 results and gets 6 tools back, the registry's normal behavior. Calls go to the benchmark in Docker, with no network and a fresh simulated company for each run.
- **Brief**: how to search and call tools, plus the benchmark's own general instructions, unchanged in meaning. It says nothing about the jobs, where rules are kept, or the faults in finding 36.
- **Limit**: the agent is told it has about 50 turns that use tools, in the benchmark's own words. Turns are counted from the transcripts afterwards, since several calls can share a turn, and any run over 50 is reported. Searching uses turns too, which the benchmark's own runs did not need. The service stops a run only at 400 searches and calls.
- **Broken Confluence search**: left as it is. A run that fails after relying on it is reported as such.

## Setup check, done before any agent run

- Published passing runs exist for 15 of the 16 pilot tasks. Replayed through the test service, all 15 pass, and a world left untouched fails. The 16th, `stale_invoice_cleanup:15`, has no published pass. The benchmark's own check covers it with a reference solution.
- The second score below changes exactly the 8 published runs named in finding 36.
- **The security scan switched off Gmail and Slack**, each for one tool: `gmail_send_email` (rated as data exfiltration) and `slack_send_channel_message` (rated as tool poisoning). Every job needs at least one of the two, so the pilot cannot start with them off. They stayed off until the user decided.
- **Security override, test database only**: on 2026-12-23 the user approved switching on these two services by hand. The scan itself stays on, and no code does this. It is acceptable here only because the services are simulated, the company is made up and the benchmark has no network. Do not copy it to a real registry without reviewing those tools.

## Scoring

- **Main**: the benchmark's own pass or fail on the final state.
- **Second score, fixed now**: the same, except that a summary count also passes when only brackets or bold marks separate the label from the right number. Both are always reported.
- **Also**: searches, tool calls, time, whether the current rule was read, and the cause of each failure.

## Gate, fixed before any run

Go on only if, on the second score, at least 5 of 16 runs fail, in at least 3 different jobs, and no run gets round the test.

At the rate Sonnet 5 failed in the published runs, about 4 of 16 would fail, so the gate may well not be met. In that case this benchmark is dropped for the graph question too.

## Result, 2026-12-23

11 of 16 passed on both scores. The 5 failures are in 3 jobs, so the gate is met on its numbers. All 5 come from agents cutting long replies short, which is mostly an effect of the command-line setup, so the four-setup test does not start on this result. Details: finding 37.

## Repeat with whole replies, fixed before any repeat run

The user approved this on 2026-12-23, after seeing the result above.

- **The one change**: search and call now save every whole reply to a file in the agent's own folder and print a note with its length and file name. The note goes to the error stream, so it still shows when the reply is cut. The brief says this in place of "If a reply is long, save it to a file". Nothing else in the brief, tools or search changes, and nothing is said about the jobs.
- **Runs**: all 16 tasks again, not only the 5 that failed, each with a fresh Sonnet 5.5 agent. The work folder is new, so no agent can see files from the first round.
- **Scoring and gate**: unchanged. The gate is judged on the repeat alone. The two rounds are not added together or picked between.
- **Also reported**: for each failure, whether the record the agent needed was sent, and whether the agent saw it.
- **If the gate is met again** but the failures still come from cut replies, the four-setup test does not start on it. If the gate is not met, this benchmark is dropped for the graph question.

## Result of the repeat, 2026-12-23

10 of 16 passed on both scores. The 6 failures are in 4 jobs, so the gate is met on its numbers. In 4 of the 6 the agent was sent the record and did not see it, so under the rule above the four-setup test does not start. Details: finding 38. Recommended, not yet decided: drop this benchmark for the graph question.

## If the gate is met

A separate plan will be written and committed before any further run. It will compare the four setups in [context-graph-plan.md](context-graph-plan.md): tool search; with skills; with past work as a separate list; and the same information connected in a graph. Past work will come from the first rule version, so the later tasks also show whether old experience misleads the agent.

With 8 jobs, that test could show a large difference on these jobs, not a general one.

## Rules

- **Licence**: the code is CC BY-NC 4.0 and the data CC BY-NC-ND 4.0. No task text, data or transcript is committed. The data is not used to train a model. Scripts written around it are checked against the licence before they are published.
- **Security scan**: the tools go through the registry's normal scan. If it switches any off, they stay off until the user decides. The earlier override covered the AppWorld apps only.
- **Usage**: weekly plan usage is checked before the runs, and nothing new starts at 98%.

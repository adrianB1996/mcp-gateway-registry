# Test plan: does past work, plain or as a graph, help an agent finish tasks on AppWorld?

*Written 2026-12-22, before any download or run of this test, and amended the same day after the setup check, before any agent run. Replaces [context-graph-plan.md](context-graph-plan.md), which stopped after its pilots because many of that benchmark's checks were unfair (finding 32).*

**Status, 2026-12-22: stopped at the gate.** The reference passed 19 of 20 and tool search 18 of 20, so there was no gap to close (finding 33). On the 18 hardest training tasks tool search passed 14, one failure short of that step's gate (finding 34). The four setups were not built, and AppWorld is dropped for this question.

## Why AppWorld, and what is different from last time

[AppWorld](https://github.com/StonyBrookNLP/appworld) has 750 tasks over 9 everyday apps with 457 APIs, Apache 2.0. A task passes only if the final state of every app is right, any route to it counts, and unrequested changes fail it.

We tried it on 2026-12-18 (findings 17 and 18). Three local models each finished 0 of 20 practice tasks, so it was dropped. No Claude model was tried. Claude Sonnet does the runs this time, and our bridge, which passed 4 of 4 replayed reference solutions, is reused.

Its limits: the tasks are personal ones, not business ones, and it comes without skills. Leaderboard systems reach about 90%, so it may be too easy.

## First step: a pilot of 40 runs

- **Tasks**: 20 from the practice split (`dev`, 57 tasks in 19 scenarios in this release), one from each scenario and one more, picked by a fixed hash of the task id.
- **Two setups**: the registry's tool-level search, and a reference run that is handed the 5 to 10 tools AppWorld's own solution uses, plus the call that ends a task. Order is mixed.
- **Agent**: a fresh Claude Sonnet subagent for each run, using one command that searches, calls a tool or finishes. It may loop over or filter that command, since tasks need about 40 calls. Both setups get the same prompt, including the sentence from finding 18 on how app logins work.
- **Limit**: 300 searches and calls a run. The longest reference solution outside the hardest split uses 244.
- **Registry**: a new test database with AppWorld's apps among the same 525 real servers as in finding 17. A search asks for 10 results, the registry's default, and gets 6 tools back, because the registry lets one kind of result fill at most 60% of an answer. The security scan stays on. If it switches off an AppWorld app, stop and ask the user.
- **Security override, test database only**: the scan switched off nine of the ten AppWorld apps, each for one read-only tool, `show_account`, which it rated as high-risk tool poisoning. Its description only says that it shows account details, including private ones. The user approved switching these nine on by hand on 2026-12-22. The 35 filler servers the scan switched off stay off, and no code does the override. It is acceptable only because the people and data are made up. Do not copy it to a real registry without reviewing those tools.
- **Worlds**: each run has its own AppWorld servers, because one server holds one task. At most five runs at once.

**Before any agent run**: replay the reference solutions of all 20 tasks through the bridge, and read their checks against the request and the API docs. A task that does not replay, or that checks something neither one says, is replaced by the next in hash order, and the replacement is written here. **Done: all 20 replays passed every check, each check follows from its request, and nothing was replaced.**

## Gate, fixed now

Go on only if all three hold:

1. The reference passes at least 10 of 20, so Sonnet can do the work.
2. Tool search passes at least 4 fewer than the reference, so there is a gap to close.
3. No run gets round the command.

If only the second fails, the test stops, and the user is told why the failed tasks failed. The gate says whether the full test is worth running. It does not rank anything.

## Second look: the hardest training tasks

*Added 2026-12-22, after the pilot's result and before any run of this step. The user agreed to it.*

The pilot's tasks were mostly easy, so this asks whether tool search alone fails often enough on hard tasks for skills or past work to have something to fix.

- **Tasks**: all 18 training tasks at AppWorld's hardest level. They are 6 scenarios with 3 versions each, so they are not 18 separate tests. The report also counts how many scenarios failed.
- **Setup**: tool-level search only, once per task, with the pilot's registry, agent, model and prompt.
- **Limit**: 600 searches and calls a run instead of 300, because three of the reference solutions use 191 to 202 calls and the limit itself must not cause a failure.
- **Gate**: if at least 5 of the 18 fail, the four-setup test is worth proposing. If fewer fail, AppWorld is dropped for this question. Each failure's cause is reported either way, since a graph can only fix those that come from missing know-how.
- **Checks before any run**: all 18 reference solutions were replayed and passed every check. Each check was read against its request and nothing was replaced. **Correction after the run:** one scenario's check was faulty and this reading missed it (finding 34).

**Result: 4 of 18 failed, so the gate was not met.** Three of the four come from that faulty check and one from a rule missing in our brief (finding 34).

## If the gate passes

The four setups stay as agreed: tool search; with skills; with past work as a separate list; the same connected in a graph. Setups 3 and 4 hold the same information. Comparisons stay 2 against 1, 3 against 2 and 4 against 3, paired by task, clear only when the bootstrap interval and the sign-flip test agree after Holm correction.

- **Skills** are written from the API docs alone, by a model that sees no task (`scripts/graph/appworld_skills.py`), and frozen before any run. AppWorld asks that its data is not posted in readable form, so they cannot go in a public repository. The test service gives them out instead of the registry.
- **Past work** comes from the 90 training tasks (30 scenarios, none shared with the test splits). AppWorld's rules forbid learning from its test tasks, so past work teaches how the apps behave, not a version of the same task.
- **What the record says about each past job** is settled before setups 3 and 4 are built. The agent's own runs carry no outcome, and an agent that repeats a mistake would teach it (finding 31).
- **Main test**: tasks from the test splits, which are only scored, never read. The number is set from the pilot's usage, before the run.

## Rules

- No AppWorld task text, API output or transcript is committed or posted. Only task ids and totals.
- No API keys or paid services. Plan usage is checked before each batch, and nothing new starts at 98% of the week.
- The download (the `appworld` package, its unpacked app code and its data, 182 MB) was approved by the user on 2026-12-22. AppWorld's code runs only in Docker.

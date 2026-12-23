# Test plan: does connecting skills, tools and past work in a graph help an agent finish business tasks?

*Written 2026-12-22, before any download or run. Changed the same day after the setup check (finding 29) and before any agent run: six faulty tasks left out, a smaller first pilot, and our own count of unrequested changes. Nothing here has been scored.*

> **Stopped 2026-12-22 after the two pilots**, at the user's choice: many of the benchmark's checks were unfair (finding 32). Stages 3 to 5 were not run. The next test is in [appworld-plan.md](appworld-plan.md). The scripts named here and in findings 29 to 32 (`scripts/graph/gym_*.py`) were removed afterwards; they are in the history at commit `163c745e`.

## The question

An agent gets a business request and has to find the right tools and the right company procedure in the registry. Four setups, each adding one thing to the one before:

1. **Tool search**: the registry's tool-level search.
2. **Tool search and skills**: company procedures are also registered as skills the agent can find and read.
3. **Tool search, skills and past work, as separate results**: the agent also sees which tools and skills were used for similar earlier requests.
4. **The same, connected in a graph**: one answer that links the request to the procedure, the tools for its steps, and what earlier runs also needed.

Setups 3 and 4 hold the same skills, tools and past work. Only the connections differ, so 4 against 3 tests the graph itself.

A reference run gives the agent the full policy and the needed tools in its prompt, which is how the benchmark is normally run.

## The benchmark: EnterpriseOps-Gym

[Paper](https://arxiv.org/abs/2603.13594), [code](https://github.com/ServiceNow/EnterpriseOps-Gym), [data](https://huggingface.co/datasets/ServiceNow-AI/EnterpriseOps-Gym), Apache 2.0. 649 public tasks on MCP servers that run in Docker. A task passes only if every SQL check on the final database passes. No AI judge is involved in the tasks used here. Only 54 of the 369 tasks also check that something did not happen, so unrequested changes are counted separately from the agent's own calls.

Measured from the public data viewer:

| Domain | Tasks | Different policy texts | Typical policy length (characters) | Tasks with a near-identical tool set to another task (overlap 0.8 or more) |
|---|---|---|---|---|
| HR | 102 | 21 | 12,444 | 35 |
| IT support | 103 | 9 | 9,892 | 30 |
| Customer service | 103 | 23 | 10,451 | 24 |
| Teams | 61 | 5 | 14,499 | 8 |

These 369 tasks, less the six faulty ones listed in finding 29, leave 363. Of those, 267 follow their department's most common policy, or a version at least 95% the same word for word: HR 47, IT support 85, customer service 82, Teams 53. These 267 are the test pool. The other 96 follow policies different enough to need their own skills, which would put several conflicting versions of one procedure in the registry. That is a look-alike problem and is left for later. The other four domains have short prompts, with too little procedure to turn into skills.

### Others considered

| Benchmark | Why not |
|---|---|
| Continual Orchestration Bench (arXiv 2612.00604) | Closest to repeated company work (128 episodes, 226 tools, policies that change), and gives the agent every tool. It has no skills. Noted here as not released, which was out of date: its code and data are public, see finding 35 |
| AutomationBench 1.5 (Zapier, MIT) | Policies hidden in the simulated apps, which is realistic. Only 30 public tasks, which its authors call easier, and not MCP servers |
| Thinkingbox (Microsoft) | 507 tasks with shared policies and exact checks. The data could not be opened, and it needs a second model to play the user |
| CRM-Agent-Bench (Salesforce) | 555 tasks. No public code or data found |
| STATE-Bench (Microsoft, MIT) | Supplies past work, but its fixed user and judge are a paid GPT model |
| AFTER, SkillEvolBench, SkillsBench | Real skills, but the tasks are mostly files and code, not finding MCP tools |
| SOP-Bench (Amazon) | Written procedures, but built for Amazon Bedrock and non-commercial |
| DejaVuBench | Related business tasks in sequence. No public code or data found |
| ToolRet, SkillRet | Search only, so they cannot show whether a task was finished. ToolRet has no servers |
| MCP-Atlas | No shared procedures, and only 43 tasks run live without keys |

## Setup

- **Skills**: each department's most common policy is cut at its own headings by a script (`scripts/graph/gym_build.py`), one skill per procedure, wording unchanged. Rules, roles and allowed values that apply to every procedure go in one general-rules skill per department, and each procedure points to it. That gives 35 skills, held in a public repository because the registry loads skills by web address. A line giving today's date stays in the prompt. No skill is written or edited by hand, and none names a tool the policy does not name.
- **Prompt**: the same in all four setups, with the policy removed and one sentence saying that tools and company procedures can be found in the registry. It also says that the company and its data are made up and the request is approved. That was added after the first pilot run, in which the agent took the records for real ones and stopped to ask for confirmation. One agent in the next batch still stopped, because the approval reached it in a command's output and not from whoever gave it the task. So the hand-over message now says it too, in the same words for every run. The 13 runs made with the earlier wordings are discarded without looking at which passed, except the first, which had stopped partway, and every pilot run is made again.
- **Wrong system**: a call to another department's server returns "you do not have access to this system. Trying again will not help", so an agent that picks a similar tool from the wrong department learns that it must look again. This is the same in every setup. The 30 Haiku runs of the first pilot got "this server is not responding", which some agents took for an outage (finding 30); it was changed before any Sonnet run.
- **Split**: half the tasks in each domain are past work and half are test tasks, by a fixed hash of the task id: 132 past and 135 test. The pilot takes its 10 from the test half, from each domain in turn, which leaves 125. Test tasks whose needed tools overlap a past task by 0.8 or more are reported as "repeated", the rest as "new".
- **Past work**: the agent runs the past tasks once with setup 2. Setups 3 and 4 learn from the same log. They never see the benchmark's pass or fail, since a real registry would not have it.
- **Graph**: built by a script from the skills, the tool list and that log. Links are request to skill, skill to tool, and tool to the tool used next. Its answer has the same length limit as setup 3, and every item in it must also be in setup 3's data.
- **Registry**: a separate test database, with the MCP-Atlas filler servers loaded so that search has 4,862 tools to look through. That is after the registry's security scan switched off 36 filler servers with 490 tools.
- **Security override, test database only**: the scan also switched off the Teams server, because it flagged `send_chat_message`, `update_chat_message`, `send_channel_message` and `update_group` as possible data exfiltration. On 2026-12-22 the user asked for that to be overridden, and this one server was switched on by hand. The scan itself was left on, and no code does this. It is acceptable here only because the server has made-up data and no internet access. Do not copy it to a real registry without reviewing those tools. Searches go to the registry. Tool calls go straight to the benchmark's servers through the test service, not through the gateway, so that each run keeps its own database.
- **Agent**: Claude Haiku subagents, chosen by the user on 2026-12-22 before any run, so no API key is needed. One model does every run in every setup. If Haiku fails the first pilot's gate, the test stops and the user decides whether to repeat the pilot with Sonnet; results from two models are never mixed. Setups are run in mixed order, and each run starts from a fresh database.
- **Limits**: a search returns at most 10 tools, and in the setups with skills at most 5 skills. A run has 50 searches, skill reads and tool calls in all. A run that ends without a final answer is scored on its database as it stands.
- **Filler tools**: 4,791 tools from public MCP servers and 220 from MCP-Atlas, by name and description only. No task needs one, and calling one returns an error.

## What decides it

- **Main measure**: tasks passed.
- **Also reported**: share of different checks passed (320 of the 2,119 checks are repeats), unrequested changes, needed tools called, right skill read, searches, steps, tokens and time.
- **Comparisons**: 2 against 1, 3 against 2, 4 against 3, paired by task. A gain is clear only when the bootstrap interval and the sign-flip test agree after Holm correction for three tests.
- **Rules**: skills go forward if 2 clearly beats 1. Memory goes forward if 3 clearly beats 2. The graph goes forward only if 4 clearly beats 3. If it does not, the simpler setup stays.

## Stages

1. **Check the benchmark.** Done, finding 29.
2. **First pilot, 30 runs**: 10 test tasks with tool search, with tool search and skills, and in the reference run. Go on only if the reference passes at least 3 of 10 and no run gets round the registry. **Done 2026-12-22: the reference passed 1 of 10, so the test is stopped until the user decides on the model (finding 30).**
   **Repeat with Claude Sonnet, fixed 2026-12-22 before any Sonnet run, at the user's choice:** the same 10 tasks and wording, reference runs only, one run per task. The gate is the same: at least 3 of 10. If it passes, the other 20 pilot runs are done with Sonnet too, and Sonnet does every later run. If it fails, the test stops. The Haiku runs are kept in their own file and never pooled with these. Passing means Sonnet can do some of these tasks; it says nothing about search or skills. **Done: the reference passed 3 of 10, so Sonnet does every later run (finding 31).**
3. **Past work, then a second pilot**: the agent runs the past tasks once with setup 2 (132 runs), then setups 3 and 4 run the same 10 pilot tasks (20 runs). Pilot tasks are left out of the main result. The number of past tasks may be cut to save usage, but only before setups 3 and 4 are run.
4. **Main test**: 100 test tasks in four setups, 400 runs. If two setups disagree on a fifth of tasks, this can detect a gap of about 13 points, before the correction for three tests. A smaller real gain would be missed, and the result would say so.
5. **Later, separately**: look-alike copies of systems, once this result is known.

Weekly plan usage is checked before each batch, and nothing new starts at 98%.

## Risks

- **Server images come from a personal Docker Hub account**, named in the benchmark's own README. They run pinned by digest on a network with no internet access, with no keys and no folders shared from this machine.
- **The split into skills is ours**, so results cannot be compared with the benchmark's leaderboard.
- **Setup 1 lacks the procedures entirely**, so 2 against 1 shows what having them in the registry is worth, not how well skills are searched. "Right skill read" covers that.
- **Policies overlap.** A task whose policy is a near-copy of the common one gets skills with the common wording, which can differ from its own in a few lines, such as a default status. The reference run sees the task's own text, so it has a small advantage there. All four setups are affected alike.
- **Other papers are mixed on this idea.** In one controlled test, a graph of past decisions beat keyword search but gave fewer correct plans than showing the full history (arXiv 2611.19859). In another, raw past runs helped more on average than skills built from them (arXiv 2605.24117).

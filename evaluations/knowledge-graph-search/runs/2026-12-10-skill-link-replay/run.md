# 2026-12-10-skill-link-replay

## What and why

Memory learns which tools callers use for a use case, but not how skills and tools go together: a skill read goes through the gateway's own `get_skill_content`, which the learning pass leaves out, and a skill's text names no tools. Finding 27 found that the steps agents miss are written in the corpus's skills. This replay asks, without agent runs, whether a registry could link each skill to its tools by itself, so that a skill's steps come with the tools that do them.

- `search`: each skill body is split into sentences, or into clauses on commas, semicolons and "then" (136 pieces from 22 skills). Each piece goes through the registry's tool search, alone or after the skill's description, and the top 1 or 2 backend tools per piece are the skill's links.
- `learned from use`: the tools called in tasks where the agent read the skill. Each run counts as one user, and a tool is kept by the rule of shared use cases (`registry.brain.shared`): at least 3 other users, at least a third of the skill's reads, and no less than the tool's share of all tasks. The run being scored is left out.
- `search + learned`: both.

The corpus's own skill tool lists (`tools` on each skill) are the answer key, used only to score. They are the best case of a skill declaring `allowed_tools`, and were written with the goals, so they are close to the expected tools. Records hold a task's backend calls but not when the skill was read, so every call in a task that read the skill counts; a registry would use the audit log, which records each skill read with the caller and the time.

## Setup

| | |
|---|---|
| Date | 2026-12-10 |
| Code | `feat/brain-phase2-personal-memory` with `skill_link_replay.py` uncommitted |
| Registry | image `739fab91fb6d` (Phase 1a tool documents on), searched as the admin client; top 5 tools per query |
| Runs replayed | every filed run whose `tasks.json` records skill reads: 31 on the core corpus, 18 on long flows (`result.json` lists them) |
| Files | `step-map.json` (each piece and the tools search ranked for it), `result.json` |

```bash
D=evaluations/knowledge-graph-search/runs/2026-12-10-skill-link-replay
uv run python scripts/brain_eval/skill_link_replay.py map \
    --client-credentials .oauth-tokens/admin-bot.json --output $D/step-map.json
uv run python scripts/brain_eval/skill_link_replay.py score \
    evaluations/knowledge-graph-search/runs/*/tasks.json --map $D/step-map.json --output $D/result.json
```

## Results

### Does reading the skill help today?

Task runs whose task has an expected skill. Within task: mean completion with the skill read minus without, over tasks run both ways.

| Corpus | Read the skill | Completed | Did not read | Completed | Within task | Missed tools listed in the task's skill |
|---|---|---|---|---|---|---|
| core | 665 | 0.32 | 1,641 | 0.56 | +0.044 (63 tasks: 20 better, 19 worse) | 0.87 of 1,710 |
| long flows | 111 | 0.17 | 501 | 0.27 | -0.158 (8 tasks: 2 better, 4 worse) | 0.69 of 848 |

Agents read skills on the harder tasks, so the plain rates mislead; within the same task, reading made no difference. Yet most tools agents missed are listed in the task's own skill. In one long-flow task the agent read `offboard-employee`, used `servicedesk/grant_app_access` for "raise an IT ticket to revoke access", skipped `assetvault/return_device`, and reported the offboarding done. The skill says what to do, not which tool does it.

### Link quality against the declared lists

22 skills, 89 declared links.

| Links from | Links | Precision | Recall |
|---|---|---|---|
| search, sentences, alone, top 1 | 48 | 0.60 | 0.45 |
| search, sentences, after description, top 1 | 37 | 0.73 | 0.42 |
| search, clauses, alone, top 1 | 76 | 0.55 | 0.65 |
| search, clauses, after description, top 1 | 41 | 0.73 | 0.46 |
| search, clauses, after description, top 2 | 80 | 0.63 | 0.77 |
| learned from use, core runs | 57 | 0.61 | 0.54 |
| learned from use, long-flow runs (7 skills read) | 33 | 0.39 | 0.20 |

### What the links would list on each task

For tasks with an expected skill: the share of the tools the agent missed that the skill's links list, and links that are not among the task's expected tools, per task. Search uses clauses after the skill's description.

| Corpus | Links from | Read the skill: missed listed | Wrong per task | Did not read: missed listed | Wrong per task |
|---|---|---|---|---|---|
| core | declared (answer key) | 0.94 | 0.97 | 0.82 | 1.19 |
| core | search, top 1 | 0.48 | 0.91 | 0.34 | 0.89 |
| core | search, top 2 | 0.75 | 2.09 | 0.70 | 1.77 |
| core | learned from use | 0.46 | 1.06 | 0.60 | 1.32 |
| core | search top 1 + learned | 0.75 | 1.75 | 0.81 | 1.93 |
| long flows | declared (answer key) | 0.70 | 1.00 | 0.68 | 0.53 |
| long flows | search, top 1 | 0.52 | 1.17 | 0.26 | 0.71 |
| long flows | search, top 2 | 0.63 | 2.31 | 0.43 | 2.07 |
| long flows | learned from use | 0.71 | 3.14 | 0.17 | 1.15 |
| long flows | search top 1 + learned | 0.95 | 4.00 | 0.36 | 1.82 |

Learned links repeat what agents already do: a tool most readers skip never passes the floor, so on core tasks where the skill was read they list 0.46 of the missed tools against 0.94 for the declared lists. Search reads the steps every skill names, including the skipped ones, and picks a wrong tool for about a quarter of them. On long flows only 7 of 22 skills were ever read, and a task there spans several servers, so learned links are noisy (3.14 wrong per task).

The verdict is in [finding 62](../../../../eval_docs/knowledge-graph-search/findings-log.md#62-skills-can-be-linked-to-their-tools-without-authors-but-reading-a-skill-does-not-change-completion-today).

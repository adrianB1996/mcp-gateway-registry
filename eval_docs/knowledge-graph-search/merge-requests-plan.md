# Merge requests for knowledge-graph search: the plan

*Written 2026-12-12 from the eval's results, and updated the same day with upstream's merge rules (read from upstream `main` at `6e108f63`). Branch `feat/brain-phase2-personal-memory`, worktree `.claude/worktrees/brain-eval`. The numbers come from [finding 66](findings-log.md#66-at-5000-tools-tool-level-search-and-memory-for-repeated-long-workflows-still-pay-off-and-the-search_registry-change-adds-little) (the merge decision) and [finding 67](findings-log.md#67-a-fairness-audit-the-intervals-are-about-right-but-a-few-differing-tasks-can-make-a-result-look-clear) (the fairness audit of the statistics).*

## Where things stand

- **The eval is finished.** The recommendation:
  - merge tool-level search, on by default;
  - keep the `search_registry` change;
  - offer personal memory as an opt-in, off by default, for deployments where agents repeat multi-step workflows across servers;
  - keep shared use cases (Phase 3) and skill links out;
  - publish the eval method once its statistics are tightened.
- **Open, for the user to decide:**
  - which merge request goes first;
  - the target: the fork, or upstream `agentic-community/mcp-gateway-registry`;
  - whether Phase 3 and skill links are stripped from the memory change or kept dark behind their flags;
  - how much of the 55 MB of run records goes upstream;
  - whether to open upstream issues before the pull requests, as upstream's `CONTRIBUTING.md` asks for significant work. An issue is public, so it waits for your go-ahead.
- **Branch state:**
  - 43 commits ahead of upstream `main` at `1a09d6d7` (2026-11-28); upstream has 73 newer commits.
  - The worktree holds 176 uncommitted changes since `3de4527d`.
  - Several commits mix product code with eval runs, so each merge request is built on a fresh branch from upstream `main` with its own files, not by merging this branch.
- **The largest failure at scale is in none of these merge requests.** At 5,000 tools with look-alike copies, a quarter of task runs call a copy of the right server and none of those runs complete ([finding 65](findings-log.md#65-at-5000-tools-with-look-alike-copies-a-quarter-of-task-runs-call-the-wrong-instance-and-none-of-them-complete)). Fixing it needs its own gateway change for choosing the instance.

## The merge requests at a glance

| | Merge request | Default | Main evidence | Depends on |
|---|---|---|---|---|
| 1 | Tool-level search (Phase 1a) | On | At 5,000 tools the agent calls 0.515 of the needed tools against 0.446 (+0.069, interval +0.021 to +0.121, permutation p 0.010) | Nothing |
| 2 | `search_registry` asks for the user's goal (`use_case`) | Always on: a tool change | Normal size: completion +0.073 (p 0.004). No gain at 5,000 tools | Nothing; memory builds on it |
| 3 | Personal memory (Phase 2) | Off (`BRAIN_ENABLED=false`) | Repeated long workflows: completion +0.161, +0.167 and +0.122 in three tests, each p below 0.01. Nothing on short tasks | 2 |
| 4 | Eval method and evidence | Not product code | Findings 1 to 67 and 123 run records | The fairness changes listed below |
| 5 | Agent temperature fix | Not applicable | Unrelated to search | Nothing |

**Recommended order:** 1, then 4 so reviewers can rerun the numbers, then 2, then 3. Number 5 can go any time.

**As three pull requests:** [branch-split-plan.md](branch-split-plan.md) groups these into tool-level search (1), the eval with the temperature fix (4 and 5), and `use_case` with memory (2 and 3). It lists which file goes where and what rerunning the evals would cost on the Claude API.

How to read the numbers:
- "Needed tools called" is the share of a task's expected tools the agent called.
- Each comparison pairs the same tasks: a 95% bootstrap interval plus a sign-flip permutation p.
- Three runs per setup unless stated.

## Upstream's merge rules

*Read on 2026-12-12 from upstream `main` at `6e108f63`: `CONTRIBUTING.md`; `AGENTS.md`, which `CLAUDE.md` now points to; the `pr-review` skill and its Merge Specialist persona; `.pre-commit-config.yaml`; the CI workflows; and the ruleset on `main`.*

**How a change gets in.**
- Fork, branch from the latest `main`, and keep each pull request to one change. Don't reformat code the change doesn't need.
- Open an issue to discuss significant work before the pull request. These open issues are related:
  - [#665](https://github.com/agentic-community/mcp-gateway-registry/issues/665), agent-to-agent knowledge sharing: memory and shared use cases;
  - [#1770](https://github.com/agentic-community/mcp-gateway-registry/issues/1770), moving the keyword half of hybrid search to native text indexes, the scoring that tool-level search extends;
  - [#805](https://github.com/agentic-community/mcp-gateway-registry/issues/805), inconsistent tool extraction between search paths;
  - [#1786](https://github.com/agentic-community/mcp-gateway-registry/issues/1786), a check before a found tool is called, which touches the wrong-instance problem.
- `main` takes changes only through pull requests (ruleset `protect-main-branch`), with no force-push or deletion. Merge, squash and rebase are all allowed, and no approval count is enforced, so the maintainers decide.
- Recent merged pull requests have conventional titles (`feat(search): ...`, `fix(mcpgw): ...`, `docs: ...`). Small ones have a body with Summary and Test Plan. A large feature ([#2163](https://github.com/agentic-community/mcp-gateway-registry/pull/2163)) used Summary, What changes, Turning it on, Testing, Notes for reviewers and Follow-ups.
- Commits and descriptions carry no AI attribution lines.
- The project is Apache-2.0, and the maintainers ask contributors to confirm the licensing of what they send.
- Security problems go to AWS's vulnerability reporting page, never to a public issue.

**What the checks require.**
- **Tests:** CI runs `uv run python scripts/test.py coverage -n 8` on Python 3.14 with MongoDB 8.2. All unit tests must pass and coverage must stay at 35% or more. A bare `pytest` run is fine while iterating but is not the gate.
- **Pre-commit on every file in CI:**
  - ruff and ruff format;
  - whitespace, end-of-file, YAML, JSON, merge-conflict, private-key and case checks;
  - `detect-secrets` against `.secrets.baseline`, skipping `tests/`, `docs/` and `cli/examples/`;
  - bandit, skipping tests;
  - mypy on `registry/`;
  - `py_compile`, `bash -n` and the prose scan.
- **Large files:** locally, pre-commit refuses to add any file over 500 KB.
- **The lock file:** `uv lock --check` must pass, so a change to `pyproject.toml` needs a deliberately regenerated `uv.lock`.
- **README:** under 350 lines, and it never announces a feature.
- **Docs in the same pull request:** the feature's own page, `docs/unified-parameter-reference.md` for any setting, and `api/openapi.json` for any route. Markdown has one paragraph per line, with no hard wraps, and passes `scripts/prose-scan.py --strict`.
- **Blocker: a new setting.** It needs:
  - a row in the parameter reference with its Docker, Terraform and Helm columns filled, or a blank justified in the description;
  - an entry in `CONFIG_GROUPS` in `registry/api/config_routes.py`;
  - wiring through all three deployment surfaces, which `AGENTS.md` asks for. A fully wired setting such as `EMBEDDINGS_RETRY_MAX_INPUT_CHARS` touches the three compose files, the registry chart's values, deployment template, reserved names and a Helm unit test, and five Terraform files.
- **Blocker: a new or changed route.** It needs `api/openapi.json` refreshed by the documented procedure: a release version, no `ensure_ascii=False`, and a diff confined to the routes. `api/registry_client.py` and `api/registry_management.py` gain the route too.
- **Security rules reviewers check** (`AGENTS.md`):
  - use the canonical helpers, and fail closed;
  - key per-user stored data on the account's immutable id (`sub`), never a username;
  - apply access checks and per-tool blocks to every read the same way;
  - honor disabled flags;
  - never log personal data;
  - in an LLM tool loop, have a person confirm every call that changes something.
- **Who reviews:** every pull request gets the Merge Specialist and the Chief Architect. Changes under `registry/` add Backend, Security and SRE reviewers; `config.py` and `.env.example` add DevOps; `servers/` and `agents/` add the AI/Agent reviewer; `pyproject.toml` adds DevOps and Security.

**Where the branch stands** (checked 2026-12-12).
- Already in line:
  - bandit with upstream's settings finds nothing in the 54 changed Python files;
  - no TODO, FIXME or skipped tests;
  - tool-level search results pass through the search route's existing access checks and per-tool blocks;
  - memory checks access again with the canonical helpers before it returns `worked_before`;
  - in our own markdown the strict prose scan finds one hit (findings log, line 653). The other 201 hits are in upstream's own text.
- The rebase: upstream's 73 newer commits leave `search_repository.py` and `search_routes.py` alone. They do change `registry/core/config.py`, `registry/main.py` and `servers/mcpgw/server.py` (the MCP Skills extension, [#2163](https://github.com/agentic-community/mcp-gateway-registry/pull/2163)).
- What each merge request still needs is under "Before opening" in its section.

## 1. Tool-level search (Phase 1a)

**What it does.** Indexes each MCP tool as its own search document, so a query can match a tool's own name, description and parameters instead of only its server's entry. Setting: `SEARCH_TOOL_DOCUMENTS_ENABLED`, default `true`. The search repository in `registry/repositories/documentdb/` serves every storage backend the registry accepts (DocumentDB and the three MongoDB options), so this covers every deployment.

**What goes in.**
- `registry/repositories/documentdb/tool_search.py` (new) and the tool-document changes in `registry/repositories/documentdb/search_repository.py`, from commits `c8b587dd` and `e9cba452`.
- The `search_tool_documents_enabled` setting in `registry/core/config.py`, with its lines in `.env.example` and `docs/unified-parameter-reference.md`.
- Tests:
  - `tests/unit/repositories/test_tool_search_documents.py`
  - `tests/unit/repositories/test_search_stale_embeddings.py`
  - `tests/unit/repositories/test_search_single_vector_query.py`
- Not the eval run folders that `c8b587dd` also added.

**Evidence** (findings 24, 26, 32, 35, 65, 66 and 67):
- **Search:** NDCG@10 0.896 to 0.964 on the enterprise pack, and 0.805 to 0.886 at 5,000 tools with look-alike copies.
- **Tool choice at 5,000 tools:** needed tools called 0.446 to 0.515 (+0.069, +0.021 to +0.121, p 0.010). It holds under Holm's correction among the comparisons fixed before scoring.
- **Across four tests** (two corpora with `nemotron`; the enterprise pack unpadded and at 5,000 tools with `gemma4:12b`):
  - needed tools called +0.034 pooled (+0.014 to +0.054);
  - completion +0.029 pooled (+0.004 to +0.054);
  - the tests agree with each other.
- **Not won by calling more tools:** the share of called tools that were needed rises from 0.71 to 0.79 at 5,000 tools; calls per task do not change.
- **Limit:** it does not stop calls to look-alike copies.

**Before opening.**
- Run it once against a real Amazon DocumentDB, not only MongoDB CE ([finding 28](findings-log.md#28-the-documentdb-search-path-is-unit-tested-not-measured)).
- Measure indexing time and index size. One document per tool adds about 5,000 documents to the 642 server documents at the eval's largest scale.
- Rebase on upstream `main`; `search_repository.py` may conflict.
- Run upstream's gate on Linux with Python 3.14, `uv run python scripts/test.py coverage -n 8`, then `pre-commit run --all-files`. Upstream's suite does not load on Windows ([finding 18](findings-log.md#18-the-merged-code-passes-the-full-suite-on-linux)).
- Wire `SEARCH_TOOL_DOCUMENTS_ENABLED` through the three deployment surfaces and add it to `CONFIG_GROUPS`, or justify leaving it to `extraEnv` in the description. Its row in the parameter reference names a Terraform variable, `search_tool_documents_enabled`, that does not exist yet.
- Open an issue with the evidence first, linking [#1770](https://github.com/agentic-community/mcp-gateway-registry/issues/1770) and [#805](https://github.com/agentic-community/mcp-gateway-registry/issues/805).
- Say in the description why the evidence comes from our eval and not from upstream's `scripts/benchmark_search.py`: that benchmark needs a deployment's ground truth, which is not in the repository. Offer to run it on a maintainer's data.

## 2. `search_registry` asks for the user's goal

**What it does.** Adds an optional `use_case` parameter to the gateway's `search_registry` tool, with a description that asks the agent to say in one sentence what the user is trying to do. With memory off, the registry does nothing with it: the gain comes from the agent stating the goal before it searches.

**What goes in.**
- `servers/mcpgw/server.py`:
  - the parameter, `_clean_use_case` and `MAX_USE_CASE_LENGTH`;
  - the description, without its parts about `worked_before`, which come with merge request 3.
- `registry/api/search_routes.py`: accept `use_case`. Check what the route needs when memory is off.
- Tests in `tests/unit/servers/mcpgw/`.

**Evidence** (findings 51, 66 and 67):
- **Normal size**, 204 short tasks with tool-level search:
  - completion +0.073 (+0.026 to +0.122, p 0.004);
  - needed tools called +0.044 (+0.008 to +0.082, p 0.020).
- **At 5,000 tools**, completion is unchanged with either search. Needed tools called:
  - +0.017 with server-level search (p 0.43);
  - +0.049 with tool-level search (p 0.052): a lead, not a result.
- **Pooled over the three tests:**
  - needed tools called +0.036 (+0.012 to +0.060), and the tests agree;
  - completion differs between normal size and scale.

**Before opening.**
- The search request gains `use_case`, which changes the API contract: refresh `api/openapi.json`.
- Rebase over upstream's changes to `servers/mcpgw/server.py` (the MCP Skills extension, [#2163](https://github.com/agentic-community/mcp-gateway-registry/pull/2163)).
- Keep `use_case` out of the logs: it is the user's own words.
- Run the same checks as merge request 1.

**A choice.** This is small enough to fold into merge request 1 or 3. It is kept apart here because it changes the gateway's own tool, which every client sees, and reviewers may want to judge that wording on its own.

## 3. Personal memory (Phase 2), opt-in

**What it does.** With `BRAIN_ENABLED=true`, the registry remembers which tools each caller used after a search. When the same caller searches for something similar, matched on `use_case`, the registry returns those tools as `worked_before`. Search results themselves never change. Off by default.

**What goes in.**
- `registry/brain/`:
  - `__init__`, `access`, `constants`, `hooks`, `learning`;
  - `memory`, `repository`, `schemas`, `service`.
- API and startup:
  - `registry/api/brain_routes.py`;
  - the brain hooks in `registry/api/search_routes.py`;
  - startup in `registry/main.py`.
- Settings and docs:
  - the `BRAIN_*` settings in `registry/core/config.py`, `.env.example` and `docs/unified-parameter-reference.md`, except `BRAIN_SHARED_*` and `BRAIN_SKILL_LINKS_*`;
  - `docs/brain.md`.
- The `worked_before` parts of the `search_registry` description in `servers/mcpgw/server.py`.
- Tests: `tests/unit/brain/`, except `test_shared.py` and `test_skills.py`.

**What stays out, and the choice it needs.** Shared use cases (Phase 3, `registry/brain/shared.py`) and skill links (`registry/brain/skills.py` and the skill step tools) are woven into:
- `service.py`, `repository.py`, `schemas.py` and `hooks.py`;
- `brain_routes.py` and `skill_routes.py`;
- the gateway server.

About 200 of the added lines mention them. There are two ways to handle that:
- **Strip them:** a smaller review, but careful work with its own test pass.
- **Ship them dark** behind their default-off flags, marked experimental: less work, but a bigger review.

Ordered flows (`BRAIN_MAX_FLOWS`, default 0) could go too: ordering alone added nothing (finding 58), and the run that used it added unrequested writes (finding 57).

**Evidence** (findings 42, 45, 51, 54, 59, 66 and 67):
- **Repeated long cross-server workflows**, completion:
  - +0.161 (p 0.0014) and +0.167 (p 0.0019) at normal size;
  - +0.122 at 5,000 tools (+0.044 to +0.211, p 0.0087);
  - pooled +0.148 (+0.096 to +0.200).
- Needed tools called on the same workflows: pooled +0.078 (+0.050 to +0.105).
- **It learns:**
  - level with no memory in round 1, when memory is empty; ahead by rounds 2 and 3;
  - the share of called tools that were needed rises from 0.70 to 0.77, while calls per task do not.
- **Short tasks and the enterprise pack:** no effect in five tests (pooled completion +0.003, -0.012 to +0.017).
- **Limit:** it does not stop calls to look-alike copies.

**Before opening.**
- **Key memory on the account's immutable id, not the username.** `_caller` in `registry/brain/service.py` keys memory by `username`. Upstream's rule for per-user stored data asks for the IdP's immutable id, so that a later account reusing a name cannot inherit someone's memory. `vault_principal` in `registry/egress_auth/service.py` derives it from `egress_user`, and audit records carry `subject` and `canonical_id`. This is a code change: rerun the memory unit tests and one memory eval run after it, and check that the eval's callers still get an id.
- Refresh `api/openapi.json` for the four memory routes in `registry/api/brain_routes.py` (`POST /learn`, `GET` and `DELETE /use-cases`, `DELETE /searches`), and add them to `api/registry_client.py` and `api/registry_management.py`. `POST /share` belongs to shared use cases and stays out.
- Add the 14 memory settings to the parameter reference and `CONFIG_GROUPS`. Wiring all of them through three deployment surfaces is a lot. Wire `BRAIN_ENABLED` and the privacy limits (`BRAIN_SEARCH_RETENTION_DAYS`, `BRAIN_MAX_RECORDS`) fully, and either leave the tuning knobs to `extraEnv` with a reason in the description or drop the knobs nobody needs.
- Say that memory needs `AUDIT_LOG_MONGODB_ENABLED=true`, because it learns from the audit log.
- Link the open issue on agent knowledge sharing, [#665](https://github.com/agentic-community/mcp-gateway-registry/issues/665).
- Rewrite the status and title of [merge-request-phase2.md](merge-request-phase2.md) around the opt-in.
- Say what is stored per caller and for how long: `BRAIN_SEARCH_RETENTION_DAYS` is 90 and `BRAIN_MAX_RECORDS` is 500.
- Say who can read it (`registry/brain/access.py`) and what the learning pass costs (`BRAIN_LEARN_INTERVAL_SECONDS` 900).
- Note that no real users have tried it; the design puts a pilot before Phase 4.
- Run the same checks as merge request 1.

## 4. Eval method and evidence

**What it does.** This is the harness that produced every number above:
- a frozen synthetic corpus, and fake MCP servers that record calls;
- a retrieval runner;
- a whole-task runner with learning-curve rounds;
- look-alike scale padding;
- `compare_runs.py` for paired comparisons.

It also carries the findings log and the run records.

**What goes in.**
- `scripts/brain_eval/`, `tests/unit/brain_eval/` and `tests/fixtures/brain_eval/` (corpora, 1.1 MB).
- `eval_docs/knowledge-graph-search/` (findings log and setup notes).
- `evaluations/README.md` and `evaluations/knowledge-graph-search/` (123 run folders, 55 MB).
- `docs/design/knowledge-graph-search.md`.
- Support code. Check each for anything the product should not carry:
  - the Ollama provider and token refresh in `agents/agent.py`;
  - helpers in `api/registry_client.py` and `scripts/_mongo_conn_args.py`;
  - `.gitattributes`, `.gitignore` and `pyproject.toml`.

**Making the statistics fair before it opens.** The audit in finding 67 used only the filed runs. Its findings:
- The intervals are close to right for one run against one: 4.9% to 7.4% false alarms between replicate runs, against 5% expected.
- They are too generous in two places:
  - when only a few tasks differ;
  - when runs are averaged.
- Three earlier "clear" results fail a permutation test:
  - the skill-link completion gain at 5,000 tools;
  - the skill-link completion loss with the brain off;
  - the `search_registry` selection gain with tool-level search at 5,000 tools.
- The conclusions the merge decision rests on hold.

Required changes, in `compare_runs.py` and the run pages:
1. **Permutation check.** Report a sign-flip p and the number of tasks that differ next to every interval. Call a result clear only when both agree.
2. **Run-level noise.** When an arm has several runs, resample runs as well as tasks, so run-to-run noise is in the interval. That noise has a median SD of 0.023 in completion, up to 0.087. One run against the mean of two gave 11% false alarms on needed tools called.
3. **Comparisons fixed in advance.** Fix the comparisons behind a decision before scoring, and report Holm-adjusted p for that family next to each result.
4. **Interleaved runs.** Run arms interleaved (A, B, A, B) and load the registry once per comparison. Record on each run page how many servers the security scan switched off. The original-tool and server-level comparisons ran as separate blocks, hours apart.
5. **Calls and precision.** Report calls per task and the share of called tools that were needed next to needed tools called, so a setup cannot win by calling more tools.
6. **False-alarm check.** Rerun it on replicate runs after each harness change; it should stay near 5%.
7. **Pooling.** Pool across tests with random effects, report how much the tests disagree, and label pooling chosen after seeing results.
8. **Day and image warnings.** Warn when compared runs come from different days or images. `compare_runs.py` already warns on model and corpus.

Already done: `compare_runs.py --metric needed_tools`, with a unit test.

**Upstream's checks.**
- Five files are over upstream's 500 KB limit: two `vectors.json` (never committed anyway), the two result files of `2026-12-06-use-case-replay` (2.6 and 2.1 MB), and one `tasks.json` at 512 KB.
- `detect-secrets` scans `evaluations/`, `eval_docs/` and `scripts/`. Run it against upstream's baseline first, since image digests and corpus hashes can trip its entropy check.
- `pyproject.toml` adds `langchain-ollama` to the dev dependency group for the eval's local models. Upstream's CI runs `uv lock --check`, so the merge request must include a deliberately regenerated `uv.lock`.
- `agents/agent.py` reports a missing Ollama package with `print`; use logging.
- The task runner carries out the model's tool calls without asking. Upstream's rule for LLM tool loops wants a person to confirm calls that change something; the runner is safe only because every server it reaches is a fake. Say so in the docs, and consider making the runner refuse servers that are not the eval's fakes.
- Fix the one prose-scan hit (findings log, line 653), and check that no markdown is hard-wrapped.

**The data question.** 55 MB of run records is a lot to send upstream. The options:
- **(a)** everything: ruled out, since five files are over the 500 KB limit;
- **(b)** the run pages, plus only the reports behind findings 65 to 67;
- **(c)** run pages in the repo, with the raw `tasks.json` files on the fork or as a release asset, linked from each page.

## 5. Agent temperature fix

Commit `698eabf1` leaves temperature unset for Claude Opus 4.7 and later in `agents/agent.py`, with `tests/unit/test_agent_model_sampling.py`. It is unrelated to search, so it is a small merge request of its own. Upstream has not changed `agents/agent.py` since our base, so it applies cleanly.

## Not merged

- **Shared use cases (Phase 3):** they helped only the one goal they fully covered, and held against one attacker but not three ([finding 60](findings-log.md#60-shared-use-cases-help-the-one-goal-they-fully-cover-and-hold-against-one-attacker-not-three)). They stay on the branch, off by default.
- **Skill links:** their completion gains do not pass the permutation test, and [finding 64](findings-log.md#64-skill-step-tools-cut-missed-steps-on-the-few-tasks-that-read-a-skill-but-complete-none-and-search-gives-several-steps-one-tool)'s options are still open.
- **The local `audiencelab` security-scan override:** an eval-only workaround that weakens a security control ([finding 34](findings-log.md#34-the-registrys-security-scan-disables-two-real-widely-used-mcp-servers)). It is not code and is never committed.
- **Never committed:**
  - `.env` and `.oauth-tokens/`;
  - `build_and_run.local.sh` and `docker-compose.override.yml`;
  - `extra_env/`;
  - `uv.lock` churn and `vectors.json`.

## How to build each branch

1. **Save the current state.** Commit the worktree's current state on `feat/brain-phase2-personal-memory`, so nothing lives only on disk. This needs the user's go-ahead; stage files by name and leave out everything on the never-committed list.
2. **Build each merge request's branch** from upstream `main`, taking only its files from the eval branch:
   ```bash
   git fetch origin
   git switch -c <name> origin/main
   git checkout feat/brain-phase2-personal-memory -- <paths>
   ```
   Files that mix features need hunk-by-hunk edits:
   - `registry/core/config.py`
   - `registry/api/search_routes.py`
   - `servers/mcpgw/server.py`
   - `.env.example`
   - the parameter reference
3. **Check before opening.** Run each section's checks. Then run upstream's gate on Linux with Python 3.14 (`uv run python scripts/test.py coverage -n 8`), `pre-commit run --all-files`, `scripts/prose-scan.py --strict` on our markdown, and `uv lock --check`. Where settings are wired, also run `helm unittest` and `terraform validate`.
4. **Open the pull request** from the fork against upstream `main`, with a conventional title and a description that has at least Summary and Test Plan. Commits and descriptions carry no AI attribution lines.

## Context kept for later sessions

- **Numbers:** findings 65 to 67 in [findings-log.md](findings-log.md).
- **Session history:** `.scratchpad/plan-use-case-graph-2026-12-06.md` in this worktree.
- **Analysis scripts:** the selection scoring, history rescoring, pooling and fairness audit behind findings 66 and 67 began as scratch scripts. They are in [evaluations/knowledge-graph-search/analysis/](../../evaluations/knowledge-graph-search/analysis/README.md), together with:
  - the long-flow corpus padded to 5,000 tools (the padded enterprise corpus rebuilds exactly with `build_corpus.py`);
  - the gateway image recipe for upstream's original `search_registry` tool.

  They move into `compare_runs.py` with merge request 4.
- **Upstream's rules:** the section above. A copy of upstream's `AGENTS.md` is in `.scratchpad/upstream-AGENTS.md`.
- **Naming:** name setups by what they are (server-level search, tool-level search, tool-level search with memory), not by arm letters.

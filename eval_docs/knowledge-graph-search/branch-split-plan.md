# Splitting the eval branch into three pull requests

*Written 2026-12-12. It groups the five merge requests in [merge-requests-plan.md](merge-requests-plan.md) into three pull requests and says which file goes where. The evidence, upstream's rules and each change's "Before opening" checks stay in that plan.*

## The three pull requests

| | Pull request | Default | Needs first |
|---|---|---|---|
| 1 | Tool-level search | On (`SEARCH_TOOL_DOCUMENTS_ENABLED=true`) | Nothing |
| 2 | Eval harness, statistics and findings | Not product code | Nothing in code. Its memory modes call routes that come with pull request 3 |
| 3 | `use_case` and personal memory | `use_case` always on; memory off (`BRAIN_ENABLED=false`) | Pull request 1 merged, since both change the same settings files |

Suggested titles:
1. `feat(search): index each MCP tool as its own search document`
2. `feat(eval): knowledge-graph search eval harness and findings`
3. `feat(search): opt-in personal memory for search_registry`

**Order.** Open 1 and 2 together, so reviewers of 1 can rerun its numbers with 2. Open 3 once 1 is merged.

**Where the two small merge requests went.**
- **`use_case`** (merge request 2 in the plan) is the first commit of pull request 3, `feat(mcpgw): search_registry asks for the user's goal`. Memory matches on it, and its own gain was measured without memory, so a maintainer can take that commit alone. If you would rather it ship even if memory is turned down, move that commit to pull request 1.
- **The temperature fix** (merge request 5) is its own commit in pull request 2, which changes the same file, `agents/agent.py`, for the Ollama provider.

## 1. Tool-level search

**Take whole:**
- `registry/repositories/documentdb/tool_search.py` (new)
- `tests/unit/repositories/test_tool_search_documents.py`
- `tests/unit/repositories/test_search_stale_embeddings.py`
- `tests/unit/repositories/test_search_single_vector_query.py`

**Take in part:**
- `registry/repositories/documentdb/search_repository.py`: the changes from commits `c8b587dd` and `e9cba452`, not `embed_query`, which is memory's.
- `registry/core/config.py`: `search_tool_documents_enabled`.
- `.env.example` and `docs/unified-parameter-reference.md`: that setting's lines. Fix the reference row, which names a Terraform variable that does not exist yet.
- `docs/design/hybrid-search-architecture.md`: the 16 lines on tool documents.

**Write new:** the setting's wiring through Docker Compose (three files), the Helm chart (values, deployment template, reserved names and a unit test) and Terraform (five files), and its `CONFIG_GROUPS` entry in `registry/api/config_routes.py`.

## 2. Eval harness, statistics and findings

**Take whole:**
- `scripts/brain_eval/`, except the scripts under "Leave out" below
- `tests/unit/brain_eval/`, except the tests of those scripts
- `tests/fixtures/brain_eval/` (43 files, 1.1 MB)
- `scripts/_mongo_conn_args.py`
- `evaluations/README.md` and `eval_docs/README.md`
- `eval_docs/knowledge-graph-search/findings-log.md` and `local-setup-notes.md`
- `docs/design/knowledge-graph-search.md`, trimmed so it does not describe unmerged phases as coming
- `.gitattributes`, and the `.gitignore` line for `brain-eval-calls.jsonl`

**Own commits in this pull request:**
- `fix(agent)`: the temperature fix in `agents/agent.py` (commit `698eabf1`), with `tests/unit/test_agent_model_sampling.py`.
- `feat(agent)`: the Ollama provider in `agents/agent.py`, which the eval's local models use. Replace its `print` with logging.
- `fix(api)`: `status`, `auth_scheme` and `auth_credential` on the skill registration model in `api/registry_client.py`, with `tests/unit/api/test_registry_client_skill_status.py`. The harness needs `status` to register its skills as active; without it a skill is a draft that default searches hide.
- `chore(deps)`: `langchain-ollama` in the dev group of `pyproject.toml`, with a deliberately regenerated `uv.lock`.

**Run records** (`evaluations/knowledge-graph-search/`): the run pages go in the repository, 752 KB of markdown. The raw task and result files, 482 files and 50 MB, stay on the fork and each page links to them by commit; five of them are over upstream's 500 KB limit. `vectors.json` is never committed.

**Leave out:**
- `memory_replay.py`: it imports `registry.brain`, so it goes with pull request 3.
- `combined_graph.py`: it imports `registry.brain` and replays graph links, which are not merged. It stays on the fork.
- `shared_replay.py` and `skill_link_replay.py`, with `test_shared_replay.py` and `test_skill_link_replay.py`: they test features that are not merged.
- The merge request drafts and plans in `eval_docs/knowledge-graph-search/`: `merge-request-phase1.md`, `merge-request-phase2.md`, `merge-request-summary.md`, `merge-requests-plan.md` and this file.

**A cut to make.** The task runner imports `shared_phases.py` (in `run_tasks.py`) and the poisoning test `poison.py` (in `run_baseline.py`), both for shared use cases, which upstream will not have. Recommended: remove those two modes, the two modules and their tests (`test_shared_phases.py` and `test_poison.py`), then rerun the eval's unit tests. Keeping them is less work, but it shows reviewers test modes for a feature that is not there.

**Write new:** the eight fairness changes to `compare_runs.py` and the run pages (merge request 4 in the plan), and a note in the eval's README that the runner calls tools without asking a person, which is safe only because every server it reaches is a fake.

## 3. `use_case` and personal memory

**Commit 1, `use_case`:**
- `servers/mcpgw/server.py`: the `use_case` parameter, `_clean_use_case`, `MAX_USE_CASE_LENGTH`, and the description without its `worked_before` parts.
- `registry/api/search_routes.py`: the `use_case` field.
- Its tests in `tests/unit/servers/mcpgw/test_intelligent_tool_finder.py`.
- `api/openapi.json` for the search request's new field.

**Commit 2, memory.** Take whole:
- `registry/brain/__init__.py`, `access.py`, `constants.py`, `learning.py` and `memory.py`
- `docs/brain.md`
- `tests/unit/brain/test_hooks.py`, `test_learning.py`, `test_memory.py` and `test_service.py`
- `scripts/brain_eval/memory_replay.py`

Take in part, leaving out shared use cases and skill links:
- `registry/brain/service.py`, `repository.py`, `schemas.py` and `hooks.py`
- `registry/api/brain_routes.py`: four routes, without `POST /share`
- `registry/api/search_routes.py`: the memory hook and `worked_before` in the response
- `registry/main.py`: memory's startup
- `registry/repositories/documentdb/search_repository.py`: `embed_query`
- `registry/core/config.py`, `.env.example` and the parameter reference: the 14 memory settings, not the 8 `BRAIN_SHARED_*` or the 3 `BRAIN_SKILL_LINKS_*` ones
- `servers/mcpgw/server.py`: passing `worked_before` through, and its description without the sentence about skills
- `tests/unit/brain/test_repository.py` and `test_routes.py`

**Write new,** as "Before opening" for merge request 3 in the plan lists:
- memory keyed on the account's immutable id instead of the username, followed by the memory unit tests and one memory eval run;
- `api/openapi.json`, `api/registry_client.py` and `api/registry_management.py` for the four routes;
- the settings' wiring and `CONFIG_GROUPS`, with `BRAIN_MAX_FLOWS` possibly dropped;
- the rebase over upstream's change to `servers/mcpgw/server.py` ([#2163](https://github.com/agentic-community/mcp-gateway-registry/pull/2163)).

## What stays on the fork

`feat/brain-phase2-personal-memory` stays as the full record, and the run pages link to it:
- **Shared use cases (Phase 3):** `registry/brain/shared.py`, `POST /share`, the `BRAIN_SHARED_*` settings, `test_shared.py` and `shared_replay.py`, plus `shared_phases.py` and `poison.py` once they are cut.
- **Skill links:** `registry/brain/skills.py`, `registry/api/skill_routes.py`, the skill steps in `get_skill_content`, the `BRAIN_SKILL_LINKS_*` settings, `test_skills.py`, `tests/unit/servers/mcpgw/test_get_skill_content.py` and `skill_link_replay.py`.
- **The combined graph replay:** `combined_graph.py`.
- **The analysis folder:** `evaluations/knowledge-graph-search/analysis/`, the scripts, outputs and long-flow corpus behind findings 65 to 67. Its statistics move into `compare_runs.py` with the eval pull request.
- **The raw run data** and the internal merge request drafts.

The never-committed list in the merge plan applies to every branch.

## How to build them

0. **Save the current state** (done on 2026-12-12, and pushed to the fork): commit the worktree on `feat/brain-phase2-personal-memory`, staging files by name, and push that branch to the fork. Nothing then lives only on this disk, and the run pages have a stable link for their raw data.
1. **For each pull request**, branch from upstream `main` and copy in the whole files:
   ```bash
   git fetch origin
   git switch -c <name> origin/main
   git checkout feat/brain-phase2-personal-memory -- <whole files>
   ```
   Then make the partial edits by hand, write the new parts, and commit in the order above.
2. **Check each one** as the merge plan's "Before opening" sections say, ending with upstream's gate on Linux with Python 3.14 and `pre-commit run --all-files`.
3. **Open the issues first,** once you say so, then the pull requests from the fork. You see the text of each before anything is posted.

## What rerunning the evals would cost on the Claude API

Every whole-task run so far, priced at Anthropic's list prices on 2026-12-12. Retrieval runs and replays call no model, so they cost nothing.

| Model | All runs so far, with prompt caching | Without caching | One 44-task run at 5,000 tools, with caching |
|---|---|---|---|
| Claude Haiku 5.5 | $30 to $40 | $85 to $95 | about $0.20 |
| Claude Sonnet 5.5 | $520 to $700 | $1,710 to $1,890 | $3 to $4 |
| Claude Opus 5.5 | about $1,400 | about $3,790 | about $8 |
| Claude Fable 5.2 | about $2,670 | about $7,580 | about $16 |

In a range, the low end has thinking off, which Claude Sonnet 5.5 and Claude Haiku 5.5 allow, and the high end has it on. Claude Opus 5.5 and Claude Fable 5.2 always think. The 18 runs at 5,000 tools on 2026-12-11 would together cost about $150 on Claude Opus 5.5 with caching.

How the figures were worked out (`evaluations/knowledge-graph-search/analysis/scripts/token_cost.py`):
- **What ran:** 10,238 agent task runs with 61,211 model calls. The 6,318 runs on `gemma4:12b` recorded their input: 461 M tokens, about 10,800 a call. The 3,476 runs on models that did not report tokens are estimated from the per-call average on the same corpus.
- **Tokenizer:** the counts are Gemma's. They are scaled up by 30% for Claude's tokenizer, which is a guess: Anthropic says its newer tokenizer gives about 30% more tokens than its older one, and nothing compares it with Gemma's.
- **Output:** the visible output, the tool calls and answers, is about 4 M tokens. Thinking is assumed at 300 tokens a call, also a guess.
- **Caching:** within a run the tools and system prompt are fixed, and each task's prompt grows by appending, so with automatic prompt caching most input is a cache read. That cuts the bill by about two thirds.
- **Not used:** the Batch API halves prices but suits an agent loop badly, since each step needs the previous answer. Amazon Bedrock has its own price list, and its regional endpoints add 10%.
- **Unknown:** a Claude model may need more or fewer calls per task than the local models did.

# Findings log: knowledge-graph search

Findings from the eval of the plan in [docs/design/knowledge-graph-search.md](../../docs/design/knowledge-graph-search.md), in the order they were found. Runs are filed in [evaluations/knowledge-graph-search/](../../evaluations/knowledge-graph-search/README.md). Local environment details are in [local-setup-notes.md](local-setup-notes.md).

| # | Finding | Status |
|---|---|---|
| 1 | The harness scored every tool lookup as zero | Fixed |
| 2 | The stock agent prompt stops a small model from searching | Fixed |
| 3 | The invoke tool's docstring pointed models at display names | Fixed |
| 4 | Windows line endings broke the corpus hashes | Fixed |
| 5 | Security: the eval needs the SSRF guard relaxed locally | Worked around, local only |
| 6 | A five-minute token cannot cover a run | Fixed |
| 7 | Today's search ranks tools by keyword overlap inside server hits | Decided: Phase 1 target |
| 8 | `qwen3:8b` cannot chain tool calls | Decided: model changed |
| 9 | A larger local model nearly doubles completion | Decided: `nemotron-3.5-lightning` |
| 10 | Prompt reading, not generation, was the bottleneck | Fixed |
| 11 | Arm A whole-task baseline: 0.64, chaining still weak | Decided: Phase 1 goes ahead |
| 12 | The agent sometimes calls a destructive tool nobody asked for | Open |
| 13 | The eval is deterministic | Decided: paired tests are sensitive |
| 14 | The prebuilt image tag moves, and its digest was not recorded | Open |
| 15 | The full test suite passes on Linux, not on Windows | Worked around |
| 16 | Tool annotations (#1818) are already upstream | Decided: dropped from Phase 1 |

---

## 1. The harness scored every tool lookup as zero

- **Found**: the first retrieval baseline scored 0.00 on all 130 tool lookups and all 40 collision cases, while server and skill lookups scored 0.85 and above.
- **Evidence**: `registry/repositories/documentdb/search_repository.py` drops `tool` from the searchable types, because tools live inside their server's document. A search for `entity_types: ["tool"]` alone returns nothing by design; `["mcp_server", "tool"]` returns tools. [Retrieval baseline](../../evaluations/knowledge-graph-search/runs/2026-11-28-retrieval-arm-a-core/run.md).
- **So what**: the harness measured an empty query, not search. Agents already ask for both types, so the harness now matches what they see.
- **Action**: `ENTITY_TYPES["tool"]` is `["mcp_server", "tool"]` in `scripts/brain_eval/harness.py` (commit `0e386a25`).
- **Status**: fixed.

## 2. The stock agent prompt stops a small model from searching

- **Found**: with `agents/system_prompt.txt`, `qwen3:8b` answered tasks in prose and never called a tool. With a short prompt that says the systems are reachable through the registry, it searched and called tools.
- **Evidence**: smoke runs on 2026-11-28; the stock prompt says to try built-in tools first and carries examples for other servers.
- **So what**: a whole-task score of zero would have measured the prompt, not search.
- **Action**: `run_tasks.py` uses its own `EVAL_SYSTEM_PROMPT` and records it in every report; `compare_runs.py` warns when two runs used different prompts.
- **Status**: fixed.

## 3. The invoke tool's docstring pointed models at display names

- **Found**: models passed `"Ledgerline General Ledger"` as `server_name` instead of `/ledgerline`. The tool described the argument as "the name of the MCP server".
- **Evidence**: `agents/agent.py` `invoke_mcp_tool`; smoke runs on 2026-11-28.
- **So what**: tasks failed on a naming slip, not on search. The agent's path check raises on a bad name by design (the security tests require it), so one slip ends the task.
- **Action**: the docstring now says to pass the search result's `server_path`.
- **Status**: fixed. A bad path still ends the task; that is deliberate.

## 4. Windows line endings broke the corpus hashes

- **Found**: on Windows, `corpus.json` checked out with CRLF and no longer matched `manifest.json`, and `build_corpus.py` wrote CRLF files, so padded corpora never matched and a rebuild rewrote all 24 fixtures.
- **Evidence**: commits `0e386a25` (`.gitattributes`) and `d642d46c` (`build_corpus.py`).
- **So what**: every run on Windows would have been flagged as using an unknown corpus.
- **Action**: `.gitattributes` keeps the fixtures LF; `build_corpus.py` writes LF on every platform. Core, 1,000 and 10,000-tool corpora now match the manifest byte for byte.
- **Status**: fixed.

## 5. Security: the eval needs the SSRF guard relaxed locally

- **Found**: the registry and the auth server's MCP proxy both refuse private upstream addresses, and the fake servers sit at `host.docker.internal`. Every gateway call failed with "Upstream MCP server blocked by egress policy".
- **Evidence**: auth-server logs, 2026-11-28. The prebuilt images check the allowlist in the auth server too, but this branch's `docker-compose.prebuilt.yml` passes it to the registry only.
- **So what**: the eval cannot run without an override, and the override lets anyone who can register a server reach services on the Docker host.
- **Action**: `SSRF_ALLOWED_HOSTS=host.docker.internal` in the gitignored `.env`, passed to the auth server through the gitignored `docker-compose.override.yml`. Both are flagged in [local-setup-notes.md](local-setup-notes.md#security-overrides) and in the eval README. Nothing in the code depends on them.
- **Status**: worked around, local only. Branching Phase 1 from upstream `main` removes the need for the override file; the allowlist entry stays.

## 6. A five-minute token cannot cover a run

- **Found**: Keycloak's access token lives 300 seconds; the registry's 8-hour token endpoint accepts only a browser session.
- **Evidence**: `POST /api/tokens/generate` returned 401 with a bearer token.
- **So what**: a full run (an hour) would fail partway with 401s.
- **Action**: `scripts/brain_eval/auth.py` mints tokens with the client credentials grant; the runner refreshes before each task as needed. The 60-minute nemotron run minted 86 tokens with no authorization failures.
- **Status**: fixed.

## 7. Today's search ranks tools by keyword overlap inside server hits

- **Found**: tool-capability lookups score top-1 0.33 with recall 0.92, and in 19 of 40 collision cases the right copy of a generic tool is not in the results at all.
- **Evidence**: [retrieval baseline](../../evaluations/knowledge-graph-search/runs/2026-11-28-retrieval-arm-a-core/run.md). In upstream `main`, each server has one vector built from all its tools; tools are ranked inside server hits by keyword overlap (`_score_tool_relevance`, 0.5 per query word in the name, 0.3 in the description) and capped at `max(3, 0.6 x max_results)`.
- **So what**: the right tool is found but rarely first, and a generic tool can only surface through its server's rank. This is the gap Phase 1 targets.
- **Action**: Phase 1 plan in the design doc: a vector per tool with server context, ranked on its own.
- **Status**: decided.

## 8. `qwen3:8b` cannot chain tool calls

- **Found**: completion 0.37 on 222 tasks: 0.56 with one expected tool, 0.19 with two, 0.00 with three. 58 tasks called no tool at all.
- **Evidence**: [qwen3:8b run](../../evaluations/knowledge-graph-search/runs/2026-11-28-tasks-arm-a-qwen3-8b/run.md).
- **So what**: most of the gap was the model, so search changes would have been hard to see.
- **Action**: compare larger local models (finding 9).
- **Status**: decided.

## 9. A larger local model nearly doubles completion

- **Found**: on the same 45 tasks: `nemotron-3.5-lightning:30b` 0.69, `qwen3.6:35b` 0.62, `qwen3:8b` 0.33. Both large models beat `qwen3:8b` with paired intervals well above zero; the two large models are not separated (+0.07, interval -0.07 to +0.20), but nemotron is faster and the only one to complete a three-tool task. `inkling-2-mini` was stopped at 146 seconds a task.
- **Evidence**: [model comparison](../../evaluations/knowledge-graph-search/runs/2026-11-29-model-bakeoff/run.md).
- **So what**: a 12 GB GPU can run a 25 GB mixture-of-experts model usefully, because only 3B parameters are active per token.
- **Action**: `nemotron-3.5-lightning:30b` is the eval model (`run_tasks.py` default, design doc Models section).
- **Status**: decided. Caveat: `qwen3.6:35b` ran on Ollama 0.32.4 and nemotron on 0.40.19.

## 10. Prompt reading, not generation, was the bottleneck

- **Found**: Ollama read prompts at about 390 tokens a second in batches of 512. With most weights in RAM, each batch streams them across PCIe. At 4,096 prompts read at about 1,600 tokens a second; generation was unchanged.
- **Evidence**: [batch size run](../../evaluations/knowledge-graph-search/runs/2026-11-29-nemotron-num-batch/run.md): 45 tasks in 11.8 minutes instead of 19.3, same outcome on 44.
- **So what**: a full run takes an hour instead of about 95 minutes. Other engines would not help here: vLLM and SGLang need the model in GPU memory, and Ollama now wraps llama.cpp.
- **Action**: `OLLAMA_NUM_BATCH = 4096` in `agents/agent.py`, passed through a small `ChatOllama` subclass because langchain-ollama does not expose it.
- **Status**: fixed.

## 11. Arm A whole-task baseline: 0.64, chaining still weak

- **Found**: completion 0.64 on 222 tasks: 0.84, 0.49 and 0.21 with one, two and three tools; hidden 0.53, and 0.44 where tuning never saw the goal. Billing tasks, where the right backend depends on who asks, score 0.56 and 0.67 for the two groups.
- **Evidence**: [nemotron arm A](../../evaluations/knowledge-graph-search/runs/2026-11-29-tasks-arm-a-nemotron/run.md).
- **So what**: hidden tasks are far below the nine in ten at which Phase 2 would have no gap, so the plan goes on. Chaining and the billing guess are the gaps memory (arms C and D) is meant to close; Phase 1 cannot fix them.
- **Action**: Phase 1 next, measured against this run.
- **Status**: decided.

## 12. The agent sometimes calls a destructive tool nobody asked for

- **Found**: 13 calls in the nemotron run (11 with `qwen3:8b`) went to an action tool the task did not ask for, such as `void_invoice` when asked whether an invoice was paid.
- **Evidence**: the run reports above; counted from each task's `called` list.
- **So what**: on real systems a wrong action is worse than a missed read. Task completion does not penalise it.
- **Action**: open. Candidates: report wrong write-tool calls as their own metric in `run_tasks.py`, and check whether the tool annotations upstream already returns (`destructiveHint`) reduce them.
- **Status**: open.

## 13. The eval is deterministic

- **Found**: rerunning retrieval and the 45-task quick check with the same code, model and settings gave identical results: every lookup and every task outcome matched.
- **Evidence**: [reproduction check](../../evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-check/run.md), the first real run of `run_baseline.py`.
- **So what**: a paired difference between two arms reflects the change, not run-to-run noise, so small runs can detect real effects. It also proves Phase 0's bar: one command reproduces the baseline.
- **Action**: none.
- **Status**: decided.

## 14. The prebuilt image tag moves, and its digest was not recorded

- **Found**: the stack runs upstream's prebuilt `latest` images, and that tag changes as upstream publishes. The arm A runs do not record which image digest they used.
- **Evidence**: `docker-compose.prebuilt.yml` uses `${REGISTRY_VERSION:-latest}`; the run notes record the code commit of the eval tooling, not of the registry.
- **So what**: a later arm on a newer image could differ because of upstream changes, not the change under test.
- **Action**: re-run arm A on the exact upstream build Phase 1 starts from, and have `run_baseline.py` record the registry and auth-server image digests.
- **Status**: open.

## 15. The full test suite passes on Linux, not on Windows

- **Found**: on Windows about 100 tests fail for platform reasons: `fcntl` is Unix only, POSIX file modes, tests that start `/bin/bash`, default encodings, path separators. None is in code this branch touches. In a Python 3.14 Linux container on the stack's MongoDB network, 10,831 pass; the other 15 fail only because the Windows checkout gives shell scripts CRLF, and with LF all but one pass (that one needs `curl`, absent from the slim image).
- **Evidence**: runs on 2026-11-29; design doc status table.
- **So what**: the branch breaks nothing; CI on Linux is the real gate.
- **Action**: run the suite in Docker on Windows machines; turn on GitHub Actions in the fork.
- **Status**: worked around.

## 16. Tool annotations (#1818) are already upstream

- **Found**: the design listed "tool annotations kept (#1818)" under Phase 1. Upstream `main` already copies each tool's MCP annotations onto its search result (`_attach_tool_annotations`).
- **Evidence**: `registry/repositories/documentdb/search_repository.py` at upstream `1a09d6d7`.
- **So what**: one less item for Phase 1.
- **Action**: removed from the Phase 1 plan.
- **Status**: decided.

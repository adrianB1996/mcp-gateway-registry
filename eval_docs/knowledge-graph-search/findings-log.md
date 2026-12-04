# Findings log: knowledge-graph search

Findings from the eval of the plan in [docs/design/knowledge-graph-search.md](../../docs/design/knowledge-graph-search.md), in the order they were found. Runs are filed in [evaluations/knowledge-graph-search/](../../evaluations/knowledge-graph-search/README.md). Local environment details are in [local-setup-notes.md](local-setup-notes.md).

## Key findings so far

1. **Phase 1a makes search much better at finding tools** ([25](#25-per-tool-documents-fix-the-retrieval-gap-at-every-scale), [35](#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)). Among real vendors' overlapping documentation tools, the right one comes first 80% of the time, against 40%. A tool described in a user's own words comes first 85% of the time, against 33% (76% at 10,000 tools). The right server's copy of a generic tool is missing in 2 of 40 collision cases, against 20. Nothing else got worse, and indexing 10,000 tools takes about two minutes longer.
2. **That does not make agents finish more tasks** ([26](#26-the-retrieval-gain-does-not-reach-the-agent), [32](#32-with-realistic-data-the-gateway-client-runs-are-the-baseline-and-phase-1a-still-does-not-move-completion)). Completion goes from 0.640 to 0.649 with the legacy agent and from 0.644 to 0.662 with the generic gateway client, both within noise; on the extended corpus, from 0.630 to 0.662, interval -0.004 to +0.067 ([35](#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)). Three pairs of runs all lean the same way, so a small gain of a few hundredths is likely; a large one is not. Three-tool tasks complete 28% of the time on both arms.
3. **Search was not what held agents back.** Their own queries already found most tools they asked for. What they miss are steps the request never names, such as the trial balance in "close the books", and no search returns a result for a query nobody makes.
4. **Improvements must come from the gateway** ([29](#29-improvements-must-come-from-the-gateway-not-the-agent)). Claude, ChatGPT and Copilot cannot be given new tools or prompts, so the eval agent sees only the gateway's own tools and instructions.
5. **The eval is trustworthy within about 0.02 on a fixed registry** ([22](#22-the-eval-reproduces-outcomes-not-paths)), about 0.03 when the registry's contents change ([35](#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)), but a 56-task slice can move by 0.07 between two identical runs, so Phase 2 needs several runs per arm ([37](#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)). It now scores unrequested changes as well as completion ([30](#30-completion-ignores-unrequested-changes-clean-completion-counts-them)), and needed realistic fake data before the gateway client could be measured ([31](#31-the-gateway-client-loops-on-the-fake-servers-empty-answers)).
6. **A graph built from metadata and one built from use help different goals** ([38](#38-a-metadata-graph-helps-new-goals-a-use-graph-helps-repeated-ones)). Linking tools by shared parameters or words would show every needed tool on more tasks with goals nobody pursued before, at four to five extra tools per query. Memory of earlier use helps repeated goals, adding a tenth as many tools, and metadata barely helps those. Entities extracted by a model, the usual way to build a knowledge graph from text, did worst. A skill's declared tools did best of all, and the registry already accepts them as `allowed_tools`. Merged and capped at 3 added tools per search, the realistic kinds would show every needed tool on 12 of 39 hidden tasks that lacked one, against 5 for memory alone, though under 2% of the added tools are needed ([41](#41-a-combined-graph-would-show-every-tool-on-two-to-three-times-as-many-tasks-as-memory-at-ten-times-the-added-tools)).

**Is Phase 1a worth doing?** Yes, for search, though not as a way to raise task completion. It removes a real failure, the wrong server's copy of a tool, at little cost and with no loss elsewhere. That failure probably matters more on a real deployment, where servers overlap, than on this corpus ([24](#24-scale-barely-hurts-todays-search-on-this-corpus)). It also shows where the remaining gap is: knowing which tools a goal involves. That is Phase 2's job. Memory only helps with goals pursued before, so Phase 2 is judged on hidden tasks whose goal appeared in tuning, and the extended corpus has 56 multi-step ones ([33](#33-too-few-hidden-tasks-repeat-a-multi-step-goal-to-measure-phase-2), [35](#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)). On 56 tasks, one run per arm cannot tell a gain of 0.1 from noise, so Phase 2 is judged on three runs of each arm ([37](#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)).

## Index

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
| 14 | The prebuilt image tag moves, and its digest was not recorded | Fixed |
| 15 | The full test suite passes on Linux, not on Windows | Worked around |
| 16 | Tool annotations (#1818) are already upstream | Decided: dropped from Phase 1 |
| 17 | Upstream's test setup cannot load on Windows | Worked around |
| 18 | The merged code passes the full suite on Linux | Decided: merge is clean |
| 19 | The local build's host frontend step is redundant for Docker | Worked around |
| 20 | A Windows checkout cannot build the images | Worked around |
| 21 | The merged local build scores the same as the prebuilt images | Decided |
| 22 | The eval reproduces outcomes, not paths | Open; noise measured at about 0.02 |
| 23 | llama-server sometimes fails to load the model | Worked around |
| 24 | Scale barely hurts today's search on this corpus | Open |
| 25 | Per-tool documents fix the retrieval gap at every scale | Decided |
| 26 | The retrieval gain does not reach the agent | Decided |
| 27 | The eval agent never searches skills | Superseded by 29 |
| 28 | The DocumentDB search path is unit-tested, not measured | Open |
| 29 | Improvements must come from the gateway, not the agent | Done for the agent |
| 30 | Completion ignores unrequested changes; clean completion counts them | Fixed |
| 31 | The gateway client loops on the fake servers' empty answers | Mostly fixed |
| 32 | With realistic data, the gateway-client runs are the baseline, and Phase 1a still does not move completion | Recorded |
| 33 | Too few hidden tasks repeat a multi-step goal to measure Phase 2 | Fixed: 56 tasks |
| 34 | The registry's security scan disables two real, widely used MCP servers | Decided: enabled for the eval, flagged |
| 35 | On the extended corpus, Phase 1a lifts retrieval clearly and completion slightly | Recorded |
| 36 | Developer-docs tasks loop because the fake servers answer documentation questions with records | Mostly fixed |
| 37 | Two identical arm B runs differ by 0.07 on Phase 2's 56-task slice | Open |
| 38 | A metadata graph helps new goals; a use graph helps repeated ones | Recorded |
| 39 | The design's call attribution loses multi-step goals; a chain rule keeps them | Decided: chain rule |
| 40 | Agents' queries for one goal match weakly; memory adds little visibility | Decided: thresholds 0.5 and 1 |
| 41 | A combined graph would show every tool on two to three times as many tasks as memory, at ten times the added tools | Open: needs an agent run |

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
- **Status**: corrected by [finding 22](#22-the-eval-reproduces-outcomes-not-paths): outcomes reproduce, the paths taken do not, and on all 222 tasks about 3% of outcomes change between runs.

## 14. The prebuilt image tag moves, and its digest was not recorded

- **Found**: the stack runs upstream's prebuilt `latest` images, and that tag changes as upstream publishes. The arm A runs do not record which image digest they used.
- **Evidence**: `docker-compose.prebuilt.yml` uses `${REGISTRY_VERSION:-latest}`; the run notes record the code commit of the eval tooling, not of the registry.
- **So what**: a later arm on a newer image could differ because of upstream changes, not the change under test.
- **Action**: `run_baseline.py` now records the image and image id of the `registry`, `auth-server` and `mcpgw-server` containers in every run.md. The earlier runs all used the same images, built upstream on 2026-11-24 and pulled on 2026-11-28 (the registry container was created at 07:53:09 and never replaced); their ids were added to each run note afterwards. Those images predate upstream `main` at `1a09d6d7` by four days, so arm A is re-run on the Phase 1 base build.
- **Status**: fixed.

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

## 17. Upstream's test setup cannot load on Windows

- **Found**: after merging upstream `main` (`1a09d6d7`) for Phase 1, no test loads on Windows. A new validator requires `APP_LOG_DIR` to start with `/`, and `tests/conftest.py` sets it from `tempfile.mkdtemp()`, which is a `C:\` path on Windows.
- **Evidence**: `registry/core/config.py` (`if not v.startswith("/")`), `tests/conftest.py` (`_TEST_APP_LOG_DIR`).
- **So what**: tests on a Windows host need the Linux container. The registry itself runs in Linux containers and is unaffected.
- **Action**: run tests in Docker as described in [local-setup-notes.md](local-setup-notes.md#running-the-full-test-suite-on-windows). Not fixed here, since it is upstream code outside the Phase 1 change; worth reporting upstream.
- **Status**: worked around.

## 18. The merged code passes the full suite on Linux

- **Found**: after merging upstream `main` (`1a09d6d7`, 184 commits) into the Phase 1 branch, the full suite in the Linux container gave 12,864 passed and 3 failed. The three, in `tests/unit/test_virtual_server_nginx.py`, expect the proxy target `localhost:8888` and got the stack's `AUTH_SERVER_URL` from the worktree's `.env`. Without `.env`, all 75 tests in that file pass.
- **Evidence**: runs on 2026-11-29. The merge had no conflicts; `uv.lock` checks clean against its own `exclude-newer` cutoff.
- **So what**: the merge breaks nothing. Some upstream tests read the developer's `.env`, so a stack's settings can fail them.
- **Action**: run the suite without `.env` when checking a branch.
- **Status**: decided.

## 19. The local build's host frontend step is redundant for Docker

- **Found**: `./build_and_run.sh` without `--prebuilt` builds the React frontend on the host before building images. On this machine it failed: Vite 8 needs Node 20.19 or later (the host has 20.13), and npm did not install the Windows `rolldown` binary.
- **Evidence**: `build_and_run.sh` (frontend block before the image build); `docker/Dockerfile.registry` builds the frontend in its own `node:26` stage and copies only `/app/frontend/build` into the image.
- **So what**: the host build only matters outside Docker. Upgrading Node on the host was not needed.
- **Action**: the local script copy skips the host frontend step; documented in [local-setup-notes.md](local-setup-notes.md#windows-and-docker-desktop).
- **Status**: worked around.

## 20. A Windows checkout cannot build the images

- **Found**: with `core.autocrlf=true`, every file is checked out with CRLF. The image builds read the `exclude-newer` cutoff from `uv.lock` with `awk`, got `2026-11-16T20:52:02Z"` followed by a carriage return, and `uv` refused it, so the local build failed. Shell entrypoints copied into images would break the same way.
- **Evidence**: build log, 2026-11-29 (`error: invalid value '2026-11-16T20:52:02Z"' for '--exclude-newer'`).
- **So what**: building the stack from a Windows checkout fails without line-ending care. Upstream's prebuilt images are built on Linux, so they never hit it.
- **Action**: the worktree's 2,343 unmodified files were checked out again with LF (`git -c core.autocrlf=false checkout`), without changing git's settings. A lasting fix is a repository-wide `.gitattributes` rule such as `* text=auto eol=lf`, worth proposing upstream. Until then, a Windows machine that builds locally needs `core.autocrlf=false` for its checkout.
- **Status**: worked around.

## 21. The merged local build scores the same as the prebuilt images

- **Found**: arm A on the stack built locally from upstream `main` merged into this branch matched arm A on the prebuilt images: retrieval was identical on all 196 lookups, and whole-task completion was 0.640 on both (paired difference +0.000, interval -0.022 to +0.022, three tasks better and three worse).
- **Evidence**: [arm-a-phase1-base](../../evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/run.md) against [tasks-arm-a-nemotron](../../evaluations/knowledge-graph-search/runs/2026-11-29-tasks-arm-a-nemotron/run.md) and [retrieval-arm-a-core](../../evaluations/knowledge-graph-search/runs/2026-11-28-retrieval-arm-a-core/run.md).
- **So what**: the upstream changes since the prebuilt images (tool annotations, MCP Apps fields, newer langchain-core and langgraph) do not move the baseline. It is also an A/A test of the method: with nothing changed in search, the paired interval contains zero, as it should.
- **Action**: arm B is compared with this run (full) and [quick-repro-merged](../../evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-merged/run.md) (quick), built from the same code.
- **Status**: decided.

## 22. The eval reproduces outcomes, not paths

- **Found**: at temperature 0 with a fixed seed, reruns do not repeat the agent's exact calls and searches. On the prebuilt images, the repro check matched 30 of 45 task paths; on the merged build, the quick check matched 25 of 45 against the prebuilt run and the full run 133 of 222. Outcomes were steadier: 45 of 45 matched in both quick checks, and 216 of 222 in the full run. Of the full run's 89 changed paths, 53 differed at the first step, before the agent had seen any registry response, so the variation is in the model server, not the registry. The tool schemas the agent sends were checked and are byte-identical across the two langchain-core versions.
- **Evidence**: per-task comparison of `called` and `searches` in the run folders above; [quick-repro-check](../../evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-check/run.md), [quick-repro-merged](../../evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-merged/run.md), [arm-a-phase1-base](../../evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/run.md).
- **So what**: run-to-run noise is small but not zero: about 3% of task outcomes change in each direction, which nets to about zero. The cause is likely floating-point differences in llama.cpp with the model split across CPU and GPU (thread scheduling, or reuse of the cached prompt prefix after a different previous task); it was not pinned down. Finding 13 claimed full determinism from outcomes alone, which was too strong.
- **Action**: the evaluations index now says to treat a full-run difference inside about 0.02 as noise. A per-task flip between arms is evidence only when the totals move beyond that.
- **Status**: open (cause not confirmed); the noise level is measured.

## 23. llama-server sometimes fails to load the model

- **Found**: the first task of both runs on the merged build failed with "llama-server process has terminated: exit status 0xc0000409". Ollama's server log shows the load failing in llama.cpp's own warm-up, with "CUDA error: shared object initialization failed" in `ggml_cuda_kernel_can_use_pdl`, four times that day. Two deliberate cold loads, one with a 3,770-token prompt, loaded fine, so it is intermittent rather than tied to the prompt size.
- **Evidence**: `%LOCALAPPDATA%\Ollama\server.log`, 2026-11-29 at 12:51, 12:54, 16:53 and 20:44 UTC; `fin-close-month-1` in [arm-a-phase1-base](../../evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/run.md) and [quick-repro-merged](../../evaluations/knowledge-graph-search/runs/2026-11-29-quick-repro-merged/run.md).
- **So what**: a failed load cost the first task of a run, which marks it failed whatever the arm, and could make a comparison look worse by one task.
- **Action**: `run_baseline.py` now loads the model with the agent's options (context and batch size) before the tasks, retrying up to three times, so a failed load happens there instead. Both runs above failed that task the same way, so their comparison with each other is unaffected.
- **Status**: worked around (the CUDA failure is in Ollama's bundled llama.cpp, not this repository).

## 24. Scale barely hurts today's search on this corpus

- **Found**: padding the corpus from 167 tools to 1,007 and 10,007 left server purpose, skill and tool name lookups unchanged. Only tool capability moved: top-1 stayed at 0.33, NDCG@10 fell from 0.68 to 0.64 and then 0.61, and recall from 0.92 to 0.86 and then 0.82. The 10,000-tool drop is significant (paired difference -0.069, interval -0.146 to -0.005). On the 45-task quick check the agent completed 0.67 at 10,000 tools, as on the core corpus. The collision ladder, which the core corpus could only fill to level 10, scores 0.47 at level 25 and 0.45 to 0.47 at level 50.
- **Evidence**: [scale-1000-arm-a](../../evaluations/knowledge-graph-search/runs/2026-11-29-scale-1000-arm-a/run.md), [scale-10000-arm-a](../../evaluations/knowledge-graph-search/runs/2026-11-29-scale-10000-arm-a/run.md), both against [arm-a-phase1-base](../../evaluations/knowledge-graph-search/runs/2026-11-29-arm-a-phase1-base/run.md).
- **So what**: the filler servers are templated systems on topics the core queries never ask about (for example "Internal fleet tracker for managing fleet orders"), plus 355 copies each of `get_item`, `list_items` and `search`. A search for a core goal rarely lands on them, so this scale test measures off-topic noise and generic name collisions. It does not test several near-identical systems in the same domain, such as three HR tools, which is the harder case the plan is about. Today's search already copes with off-topic noise, so Phase 1's gains will have to show on the core corpus and the collision cases more than at scale.
- **Action**: the scale runs are arm B's scale baselines. `run_baseline.py --corpus` now runs a padded corpus end to end: it serves the filler servers, refreshes its token while registering them (12.6 minutes at 10,000 tools), and removes them afterwards (3.8 minutes) so core runs stay clean. A padded corpus with same-domain near-duplicates would be a stronger test; adding one changes the frozen corpus and manifest, so it needs a decision.
- **Status**: open (whether to add a same-domain scale corpus).

## 25. Per-tool documents fix the retrieval gap at every scale

- **Found**: Phase 1a indexes every model-visible tool as its own document, embedded with its server's name, description and tags, and ranks tools by their own score with the same result budget as before. Tool capability lookups, phrased the way a user would ask, went from top-1 0.33 to 0.85 on the core corpus (NDCG@10 0.68 to 0.90, paired +0.214, interval +0.122 to +0.301). The gain held at 1,000 tools (NDCG@10 +0.255, top-1 0.85) and 10,000 tools (+0.229, top-1 0.76). The collision ladder, where the right server's copy of a generic tool has to win, rose from 0.50 to 0.95 at level 1 on the core corpus, and to 0.93 at every level on the 10,000-tool corpus. Across all 40 collision cases, the right copy went from missing in 20 to missing in 2 (3 at 10,000 tools), and from ranked first in 19 to 30. Server purpose and skill lookups were identical in every run, and tool name lookups gained one query.
- **Evidence**: [arm-b-quick](../../evaluations/knowledge-graph-search/runs/2026-11-29-arm-b-quick/run.md), [scale-1000-arm-b](../../evaluations/knowledge-graph-search/runs/2026-11-29-scale-1000-arm-b/run.md), [scale-10000-arm-b](../../evaluations/knowledge-graph-search/runs/2026-11-29-scale-10000-arm-b/run.md), each against its arm A run on the same build.
- **So what**: the gap the plan named is closed, at scale, without moving any other category. The cost is index time: about two more minutes to embed some 9,840 tool documents when loading the 10,000-tool corpus. The 45 agent tasks at 10,000 tools took as long as on arm A, so ranking every tool document in Python on each search is not a problem at this size on MongoDB CE.
- **Action**: Phase 1a meets its retrieval targets. The change lives in `registry/repositories/documentdb/tool_search.py` and `search_repository.py`, behind `SEARCH_TOOL_DOCUMENTS_ENABLED` (default on).
- **Status**: decided.

## 26. The retrieval gain does not reach the agent

- **Found**: whole-task completion did not move: 0.649 against 0.640 on all 222 tasks (paired +0.009, interval -0.041 to +0.059), and 0.69 against 0.67 on the 10,000-tool quick check. 34 tasks changed outcome, 18 better and 16 worse, far more than a plain rerun's 6, so the agent behaved differently without doing better. A replay of the agent's own search queries explains it. Those queries are short paraphrases ("refund payment", "cancel invoice"), closer to tool names than to the capability lookups, and today's search already showed the agent every expected tool on 76% of tasks; arm B raised that to 81%. Most remaining misses are steps the request never names: "Close the books" never searches for the trial balance, "Make an offer" never for the candidate record. Only 31% of three-tool tasks showed the agent every tool, on both arms, and 34 of arm B's 49 tasks that failed with a tool never shown made one search or none. A further 13% of tasks failed although every tool was shown.
- **Evidence**: [arm-b-tasks](../../evaluations/knowledge-graph-search/runs/2026-11-29-arm-b-tasks/run.md), [agent-view-replay](../../evaluations/knowledge-graph-search/runs/2026-11-30-agent-view-replay/run.md).
- **So what**: better ranking of single tools cannot help a search the agent never makes. The bottleneck is turning a goal into its steps, which is what Phase 2's memory ("for this goal, these tools worked") is for. The plan's stop rule is not met: arm B shows the agent every tool on 73% of hidden tasks, against the 90% at which Phase 2 would have nothing to add. Arm B's agent also searched less (1.25 searches a task against 1.59) and made more extra calls (211 against 163), and 11 tasks hit an error or the step limit against 7; with rerun noise at about 3% of outcomes, those shifts are not yet a pattern.
- **Action**: Phase 1a ships for its retrieval gain, not a task gain. Phase 2 goes ahead. The replay script should join `scripts/brain_eval/`, so every arm reports what the agent saw alongside what it did.
- **Status**: decided.

## 27. The eval agent never searches skills

- **Found**: the steps the agent misses are written down in the corpus's skills. `month-end-close` says to run a trial balance before locking the period; `laptop-replacement` says to assign a new laptop and return the old one; `offboard-employee` says to list the leaver's devices and mark them returned. The eval agent's `search_registry_tools` asks only for servers and tools, and it has no tool to read a skill, so it never sees them.
- **Evidence**: `tests/fixtures/brain_eval/skills/*/SKILL.md`; `agents/agent.py` (`entity_types=["mcp_server", "tool"]`); the misses in [agent-view-replay](../../evaluations/knowledge-graph-search/runs/2026-11-30-agent-view-replay/run.md).
- **So what**: the registry already serves the procedural knowledge the agent lacks; this agent cannot use it. Two consequences. Phase 1b, indexing skill bodies, would not move task completion with this agent, and skill lookups already score NDCG@10 0.98, so it has little to show. And an agent that searched skills and followed their steps might close part of the multi-step gap without any memory; that is untested. Hand-written skills and learned use cases (Phase 3) overlap, so the plan should say which gap each one covers.
- **Action**: a skill-aware eval agent, with its own skill tools and prompt, was built and withdrawn before it ran: it changes the agent, which the gateway's users cannot do ([finding 29](#29-improvements-must-come-from-the-gateway-not-the-agent)). The finding still stands, but its cause is the eval agent, not the gateway: the gateway's own `search_registry` already returns skills.
- **Status**: superseded by finding 29.

## 28. The DocumentDB search path is unit-tested, not measured

- **Found**: the local stack runs MongoDB Community Edition, which rejects DocumentDB's `$search.vectorSearch` stage, so every eval search takes the client-side path that scores every document in Python. Production on Amazon DocumentDB takes a different path: approximate HNSW search that picks its `k` nearest documents before any filter. Writing the DocumentDB tool path showed one difference that the eval could not have caught. A separate keyword query, capped and with no score to sort on, returns the first matches in storage order, an arbitrary set when thousands of tools share a word such as "search". Upstream's server search uses the same capped, unsorted pattern, with a cap of 10.
- **Evidence**: `_vector_search_tools` and `_client_side_search` in `registry/repositories/documentdb/search_repository.py`; the "Vector search not supported" warnings in the local registry log.
- **So what**: the gains in finding 25 come from what goes into each vector and from ranking tools on their own; DocumentDB uses the same vectors and the same ranking code. How far its approximate search and candidate limits move the numbers is not measured.
- **Action**: on DocumentDB, keyword overlap now re-ranks the tool vector search's own candidates instead of adding an unsorted set; unit tests cover it. Before offering Phase 1 upstream, run arm B once against a real DocumentDB (the repository's Terraform deploys one), or ask the maintainers to. Supporting MongoDB's own `$vectorSearch` would give local and Atlas setups in-database vector search; that is a separate change.
- **Status**: open (one real DocumentDB run).

## 29. Improvements must come from the gateway, not the agent

- **Found**: the gateway is meant for clients we do not control, such as Claude, ChatGPT and Copilot. They connect to the gateway's MCP server (`servers/mcpgw`) and use its tools as published: `search_registry`, which searches every entity type at once and so returns tools and skills together; `get_skill_content`, which returns a skill's SKILL.md; `list_skills`, `list_services`, `list_agents`, `get_custom_entity` and `healthcheck`; and the server's instructions, which tell the client to start with `search_registry` and to fetch skills with `get_skill_content`. The eval agent does not match them. Its search tool, `search_registry_tools` in `agents/agent.py`, asks the registry only for servers and tools, and the eval prompt tells it how to search and when to repeat.
- **Evidence**: `servers/mcpgw/server.py` (the `FastMCP` instructions and the `@mcp.tool` functions); `agents/agent.py`; `EVAL_SYSTEM_PROMPT` in `scripts/brain_eval/run_tasks.py`.
- **So what**: an improvement only counts if it works without changing the client. The levers are what the gateway controls: search ranking (Phase 1a), what `search_registry` returns (skills already, and `worked_before` in Phase 2), and the gateway's tool descriptions and server instructions. A measurement only transfers to real clients if the eval agent sees what they see. The whole-task results so far measure a client that never sees skills and is coached by its prompt, so they understate what skills offer and may overstate how well a client searches.
- **Action**: proposed: rebuild the eval agent as a generic client of the gateway. It would load the gateway's MCP tools with their own names and descriptions and receive the server's instructions, with a short neutral prompt that says nothing about how to search. It keeps one stand-in, `invoke_mcp_tool`, for calling a discovered tool, because a real client would add the server to its configuration first, which a run cannot do task by task. Arms A and B then need rerunning under it, about two hours of runs.
- **Status**: done for the agent: `run_tasks.py --client gateway` is the default, and `--client legacy` reproduces the earlier runs. Its first full runs exposed a limit of the fake servers ([finding 31](#31-the-gateway-client-loops-on-the-fake-servers-empty-answers)), so arms A and B are rerun once that is fixed.

## 30. Completion ignores unrequested changes; clean completion counts them

- **Found**: a task counts as completed when the agent called every expected tool, whatever else it called. A run therefore credits a task whose agent also voided an invoice nobody asked about. Clean completion also requires no call to a tool that changes something (`read_only` false in the corpus) unless the task expects it. On every filed run it sits 0.005 to 0.04 below completion: 0.640 against 0.631 for arm A with the legacy agent (25 unrequested writes in 22 tasks), 0.649 against 0.635 for arm B, and 0.635 against 0.595 for arm A with the gateway client (43 in 27 tasks).
- **Evidence**: `scripts/brain_eval/clean_completion.py` over every filed `tasks.json` and `report.json`.
- **So what**: a gateway that steers an agent to a tool that changes something it should not have touched does harm that completion cannot see. Clean completion makes it a headline number. It does not check arguments or order, so refunding the wrong charge still counts.
- **Action**: `clean_completion.py` computes it from any filed report; `run_baseline.py` adds it to new task reports, shows it in `run.md` and adds a second paired comparison on it; `compare_runs.py --metric clean_completed` compares filed reports. This closes the gap noted in [finding 12](#12-the-agent-sometimes-calls-a-destructive-tool-nobody-asked-for).
- **Status**: fixed.

## 31. The gateway client loops on the fake servers' empty answers

- **Found**: with the generic gateway client, arms A and B both completed 0.635 of the 222 tasks (paired +0.000, interval -0.045 to +0.045), but 70 and 68 tasks hit the 25-step limit, against 7 and 11 with the legacy agent. Every one is a loop: in 57 of arm B's 68 the agent repeats the same call. A trace shows why. The fake MCP servers answer every call with a bare acknowledgement ("track_shipment completed") and no data, so an agent asked where an order is never gets an answer and keeps searching and calling. The legacy prompt hid this by telling the agent to do the steps and summarise what it did; a neutral prompt leaves it trying to answer the question, as a real client would. Adding a line telling it to stop when done changed nothing on eight looping tasks. Read-only tasks hit the limit 48% of the time on both arms (3% with the legacy agent), and tasks with a write 20% (6%). The agent fetched a skill on 42 to 43 tasks without being told to. Those tasks made more unrequested writes (0.30 to 0.38 a task, against 0.13 to 0.17), but some are the skill's own steps that the task's expected tools leave out, such as `month-end-close` ticking off the checklist with `complete_close_task`.
- **Evidence**: [gateway-arm-a-tasks](../../evaluations/knowledge-graph-search/runs/2026-11-30-gateway-arm-a-tasks/run.md), [gateway-arm-b-tasks](../../evaluations/knowledge-graph-search/runs/2026-11-30-gateway-arm-b-tasks/run.md); a streamed trace of `sup-track-3`, where `track_shipment` returned no tracking data and the agent searched again and called it again.
- **So what**: the gateway client is the right instrument, but the fake servers are not realistic enough for it. Real servers return data; ours return nothing, which costs steps, doubles run time (about two hours a run) and adds noise that can hide a real difference. The two runs measure the loops more than the search, so neither is a baseline. The skill finding is a corpus question as much as an agent one: where a skill says to do a step, the expected tools should agree with it or the task should say not to.
- **Action**: make the fake servers return small, deterministic, plausible results for every tool (a record for a read, a confirmation with an id for a write), then rerun arms A and B with the gateway client. Review the expected tools of tasks that a skill covers.
- **Update, 2026-12-03**: the fake servers now answer a read with records of the server's item type (the call's arguments, an id, a status, an amount, an owner and dates, all derived from a hash of the call so a rerun sees the same data) and a write with a confirmation and a reference. On the eight tasks that all looped before, six now end with an answer, such as the number of payments a customer made. On the full run of arm A, loops fell from 70 to 41 and tasks ending with an answer rose from 152 to 181; read-only tasks loop 24% of the time (48% before) and tasks with a write 14% (20%). Of the 41 left, 27 repeat one call three or more times after getting records back, and 10 keep searching without calling a tool. Generic records answer a question but not always the one asked, so some loops are the fixture's limit rather than the search's. Run time barely changed (109 min against 115), so model calls, not loop steps, set the pace. See [gateway-realistic-arm-a](../../evaluations/knowledge-graph-search/runs/2026-12-03-gateway-realistic-arm-a/run.md).
- **Status**: mostly fixed. The remaining loops are about one task in six on both arms and do not differ between them; the skill question stays open.

## 32. With realistic data, the gateway-client runs are the baseline, and Phase 1a still does not move completion

- **Found**: with the realistic fake servers, the generic gateway client completed 0.644 of the 222 tasks on arm A and 0.662 on arm B (paired +0.018, interval -0.027 to +0.068; 16 tasks better, 12 worse). Clean completion moved the same way, 0.626 to 0.644 (interval -0.032 to +0.068). Single-tool tasks gained most (0.786 to 0.825, interval -0.016 to +0.103); two-tool tasks fell slightly and three-tool tasks did not move (0.282 on both). Hidden tasks barely moved (+0.008). The legacy agent gave the same picture: +0.009, interval -0.04 to +0.06.
- **Evidence**: [gateway-realistic-arm-a](../../evaluations/knowledge-graph-search/runs/2026-12-03-gateway-realistic-arm-a/run.md), [gateway-realistic-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-03-gateway-realistic-arm-b/run.md).
- **So what**: two agents with different prompts and different tools agree, so the result does not depend on how the agent was built. Phase 1a's retrieval gain shows up, if at all, on tasks with one named step; it does not help multi-step goals, where the agent never searches for the unnamed steps ([finding 26](#26-the-retrieval-gain-does-not-reach-the-agent)). That is the gap Phase 2's memory targets. Three-tool tasks complete 28% of the time on both arms, but memory can only help where the goal was pursued before (finding 33). These two runs replace the 2026-11-30 gateway runs as the baseline Phase 2 is measured against.
- **Action**: measure Phase 2 (arm C) against [gateway-realistic-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-03-gateway-realistic-arm-b/run.md) with the gateway client. Keep Phase 1a: it closes the retrieval gap, costs about two minutes of indexing at 10,000 tools, and does not hurt completion.
- **Status**: recorded.

## 33. Too few hidden tasks repeat a multi-step goal to measure Phase 2

- **Found**: personal memory can only help with a goal the caller pursued before, so Goal 1 is measured on hidden tasks whose goal appeared in the tuning tasks. The corpus has 49 such tasks out of 124 hidden ones, and only 15 need more than one tool (10 need two, 5 need three). Arm B with the gateway client already completes 0.71 of the 49 and 0.60 of the 15.
- **Evidence**: the corpus's `goal_seen_in_tuning` flags; [gateway-realistic-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-03-gateway-realistic-arm-b/run.md).
- **So what**: the multi-step goals are where memory should help, since those are the steps the agent never asks for, but a paired test on 15 tasks can only show a gain of several tasks with almost no losses. Earlier summaries that judged Phase 2 on all three-tool tasks overstated what it can show: only 5 of the 39 three-tool tasks are hidden tasks with a goal memory could have seen.
- **Action**: before arm C runs, add multi-step goals that recur between the tuning and hidden splits, enough for about 50 hidden multi-tool tasks with a seen goal, and rerun arm B on the new corpus as Phase 2's baseline.
- **Update, 2026-12-04**: the extended corpus has 92 hidden tasks with a seen goal, 56 of them multi-step, from more phrasings for 15 seen multi-step goals and the developer-docs domain. Arms A and B were rerun on it ([finding 35](#35-on-the-extended-corpus-phase-1a-lifts-retrieval-clearly-and-completion-slightly)).
- **Status**: fixed.

## 34. The registry's security scan disables two real, widely used MCP servers

- **Found**: registering the six real servers of the developer-docs domain ran the registry's built-in security scan (YARA rules). It failed two and disabled them, which hides them from search and from the gateway: Context7, both tools flagged HIGH as "coercive prompt injection", and Microsoft Learn, whose `microsoft_code_sample_search` was flagged HIGH as "command injection". Context7's descriptions say "You MUST call this function before..." and "IMPORTANT: Do not call this tool more than 3 times per question"; the Microsoft trigger is not obvious from the text. The other four servers passed. Every tool description is verbatim from the vendor.
- **Evidence**: `mcp_security_scans_default` records for `/context7` and `/microsoft-learn` on 2026-12-03; registry log lines "Disabled server /context7 due to failed security scan". In the first retrieval run on the new corpus, none of their five tools appears in any result, even when searched by exact name.
- **So what**: a gateway that adds popular public servers as they are will hide some of them without the person registering them noticing, and descriptions written to steer agents are common in real servers. For the eval, their 14 tasks and 18 lookups (near-duplicate, tool-name and server-purpose) cannot succeed while the servers are disabled, in either arm. The scan is a security control, so the eval does not weaken or bypass it in code or configuration.
- **Action**: decide between measuring the registry as it ships (servers disabled; their tasks and lookups reported separately) and an explicit, local-only admin step that enables the two servers after the scan, recorded in each run's page. Either way, raise the false-positive question with the scanner's owners.
- **Decision, 2026-12-03**: the user chose to enable both servers for the eval. They were switched on with the registry's own admin toggle after registration, a local-only step that changes no code or configuration and is flagged in [the eval README](../../scripts/brain_eval/README.md#two-real-servers-enabled-after-a-failed-security-scan) and on each run page. Afterwards both rank first for their own lookups and calls to them pass through the gateway. Re-registering re-runs the scan, so the baselines use `--skip-load`.
- **A Phase 1a bug found on the way**: the first attempt left both servers' tool documents marked disabled, so search still hid their tools while the servers themselves showed as enabled. The cause: a run script that had not fully stopped had switched tool documents off and restarted the registry just before the toggle, and while tool documents are off, `_sync_tool_documents` returned without touching them, so an enable or disable in that time never reached them and they kept the old flag once switched back on. It now copies the server's enabled flag and status onto existing tool documents even while they are off (no writes of new documents, no embedding), with tests. The run script also now checks, before arm B, that search ranks both servers' tools first by name.
- **Status**: decided for the eval; the false-positive question for the scanner stays open.

## 35. On the extended corpus, Phase 1a lifts retrieval clearly and completion slightly

- **Found**: on the extended corpus (28 servers, 187 tools, 284 tasks, 252 lookups; [finding 33](#33-too-few-hidden-tasks-repeat-a-multi-step-goal-to-measure-phase-2)), with the two real servers the scan disables switched on ([finding 34](#34-the-registrys-security-scan-disables-two-real-widely-used-mcp-servers)), arm B against arm A, paired:
  - Retrieval NDCG@10 0.867 to 0.932 (+0.065, interval +0.043 to +0.088; 40 lookups better, 5 worse), top-1 0.762 to 0.897. The gain is in the two categories tool documents serve. Tool capability top-1 goes from 0.31 to 0.86. Near-duplicate lookups, where real vendors' tools overlap ("search the docs" exists on four servers), go from 0.40 to 0.80, and from 0.53 to 0.80 counting the run where the two servers were still disabled. Server purpose and skill lookups are identical; tool name +0.011.
  - Completion 0.630 to 0.662 (+0.032, interval -0.004 to +0.067; 18 tasks better, 9 worse). Clean completion 0.609 to 0.637 (interval -0.011 to +0.070). Unrequested writes fell from 52 in 31 tasks to 32 in 22, and step-limit hits from 86 to 73.
  - Phase 2's baseline: hidden tasks whose goal was seen in tuning complete 0.630 on arm A and 0.674 on arm B (92 tasks); the 56 of them that need more than one tool, 0.571 and 0.589. Hidden tasks with an unseen goal complete 0.560 on both.
  - Between runs: the 222 tasks the old and new corpus share completed 0.662 on arm B in both the realistic run and this one, with 20 tasks changing outcome; arm A went from 0.644 to 0.617, with 16 changing. The registry differed (six more servers), so this is not pure noise, but runs of the same arm can differ by about 0.03, the size of B minus A here.
- **Evidence**: [corpus-v2-arm-a](../../evaluations/knowledge-graph-search/runs/2026-12-04-corpus-v2-arm-a/run.md), [corpus-v2-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-03-corpus-v2-arm-b/run.md), with the comparisons and slices in arm B's page.
- **So what**: on real vendors' overlapping tools, Phase 1a's retrieval gain is larger than on the synthetic corpus, which supports keeping it. On completion this is the third pair of runs where arm B comes out ahead with an interval that includes zero (+0.009, +0.018, +0.032). Each is within noise; together they point to a small gain of a few hundredths, not none and not a large one. Without the developer-docs domain the difference is +0.040 (interval +0.004 to +0.075), but that slice was chosen after seeing its loops (finding 36), so it is not evidence. For Phase 2, 56 tasks is enough for a paired test to show a gain of about 0.1, five or six tasks net; 11 of the 56 are developer-docs tasks that loop.
- **Action**: corpus-v2-arm-b replaces [gateway-realistic-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-03-gateway-realistic-arm-b/run.md) as Phase 2's baseline, judged on the 92 seen hidden tasks and the 56 multi-step ones. Fix finding 36 and rerun arm B before arm C, so arm C and its baseline use the same fake servers.
- **Update, 2026-12-04**: finding 36 is mostly fixed and arm B was rerun; [docs-text-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/run.md) is now Phase 2's baseline. The rerun also showed that the 56-task slice moves by 0.07 between identical runs, which changes how Phase 2 is judged ([finding 37](#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)).
- **Status**: recorded.

## 36. Developer-docs tasks loop because the fake servers answer documentation questions with records

- **Found**: 30 of the 32 developer-docs tasks hit the 25-step limit on both arms, against 43 to 56 of the other 252 tasks. The fake servers answer a read with records of the server's item type (an id, a status, an amount, an owner), which suits an order or an invoice but not a documentation page: there is no text to answer from. An agent asked to walk through the Microsoft Learn steps for a managed identity calls `microsoft_docs_fetch` nine times; one asked to put a question to DeepWiki calls `ask_wiki_question` ten times. Real documentation servers return page text. Completion still credits most of these tasks (0.75 to 0.78), because it counts calls, not answers. A related gap: when a task hits the limit, its report keeps the calls from the call log but loses its searches and final answer, which has been true of every gateway-client run.
- **Evidence**: [corpus-v2-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-03-corpus-v2-arm-b/run.md); `docs-azure-howto-1`, `docs-repo-question-1` and `docs-library-usage-1` in both runs' `tasks.json`.
- **So what**: the domain's task results show whether the agent found and called the right tool, not whether it could finish, and its loops add run time and noise. The retrieval lookups are unaffected.
- **Action**: have the fake servers return a page of text (a title, a URL and a paragraph built from the arguments) for documentation-style servers, keep the searches of tasks that hit the limit, then rerun arm B as Phase 2's baseline.
- **Update, 2026-12-04**: both done (commit `76ab35ca`). The six developer-docs servers now carry `reply: text` in the corpus, and their reads return pages: a title, a URL and numbered steps built from the call's arguments, one page for a fetch and three for a search. A task that hits the step limit now keeps its searches, skill fetches and messages, because the runner streams the graph's state and reports the last one; a timeout still keeps only the calls. In the rerun, [docs-text-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/run.md), developer-docs step-limit hits fell from 30 of 32 to 21, tasks that finished with an answer rose from 2 to 11, and completion went from 0.750 to 0.812 (2 tasks better, none worse). The reports now show 3.4 registry searches per docs task, which the old reports had lost. Of the 21 still looping, 17 called the docs tools and kept searching or fetching after getting pages back, and 4 keep searching the registry without calling a docs tool. As with records ([finding 31](#31-the-gateway-client-loops-on-the-fake-servers-empty-answers)), a generic page answers a question but not always the one asked.
- **Status**: mostly fixed. The remaining loops are the fixture's limit; their tasks still score on whether the right tools were called.

## 37. Two identical arm B runs differ by 0.07 on Phase 2's 56-task slice

- **Found**: [docs-text-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/run.md) reran arm B with the same images, model, settings (temperature 0, seed 0) and registry contents as [corpus-v2-arm-b](../../evaluations/knowledge-graph-search/runs/2026-12-03-corpus-v2-arm-b/run.md); only the developer-docs fake servers changed. On the 252 tasks those servers do not serve, completion went from 0.651 to 0.631, with 23 tasks changing outcome (9 better, 14 worse). Phase 2's slices moved more: the 92 hidden tasks with a seen goal from 0.674 to 0.620, and the 56 multi-step ones from 0.589 to 0.518. The 45 of those 56 outside developer-docs went from 26 completed to 22 (2 better, 6 worse), none of them touched by the change. In 4 of those 8 changes, the task hit the step limit in one run and not the other.
- **Evidence**: both runs' `tasks.json`, with the paired table in docs-text-arm-b's page.
- **So what**: a whole run of 284 tasks moves by about 0.02, as [finding 22](#22-the-eval-reproduces-outcomes-not-paths) measured, but a 56-task slice moves by up to 0.07 from noise alone. That is close to the gain of about 0.1 that finding 35 said one pair of runs could show, so one run of arm C against one run of arm B could show a gain or a loss of that size by chance. Fixed sampling settings do not make GPU inference repeat exactly, and a task that is close to the step limit can tip either way.
- **Action**: judge Phase 2 on three runs of each arm, pairing each task's average completion across its runs. For the 252 tasks outside developer-docs, corpus-v2-arm-b already counts as a second arm B run; one more full arm B run makes three. `compare_runs.py` compares one run with one run and needs to accept several per side. A hidden-split run alone takes about 95 minutes, which keeps the extra arm B runs affordable.
- **Status**: open.

## 38. A metadata graph helps new goals; a use graph helps repeated ones

- **Found**: a replay of arm B's 529 search queries ([graph-link-replay](../../evaluations/knowledge-graph-search/runs/2026-12-04-graph-link-replay/run.md)) widened each search view with up to five tools linked to what it showed, using links a registry could build from metadata or from use, and counted the tasks where every expected tool then appears. On the 176 hidden tasks, 39 had a tool missing. Links by shared parameter name rescued 14 of them, shared uncommon words 10, business entities extracted by the local model 5, same server 4, the tools a skill declares 17, and memory of the same goal's tuning runs 5. On Phase 2's 56 seen multi-step tasks, 14 had a tool missing: memory rescued 5, every metadata kind 1 or 2. On the 84 hidden tasks with an unseen goal, 22 had a tool missing: skill declarations rescued 16, parameters 11, words 8, memory none, since it has nothing to remember. The cost differs as much: the metadata kinds added 2.8 to 5.0 tools per query, of which 0.3% to 2.2% were tools the task needed and 0.6 to 1.25 per query were tools that change something; memory added 0.3 per query, 8.5% needed, 0.03 that change something.
- **Evidence**: [graph-link-replay](../../evaluations/knowledge-graph-search/runs/2026-12-04-graph-link-replay/run.md), with `views.json`, `entities.json` and `scores.json`; `scripts/brain_eval/graph_links.py` and `replay_views.py`.
- **So what**: the two graphs answer different questions, so they do not compete. Metadata reaches goals nobody has pursued, which memory cannot; memory is precise on goals that repeat, where metadata adds little. The model-extracted entities did worst of the metadata kinds because the model names broad entities ("accounting period", "account balance") that every tool on a server shares, so its links mostly repeat the server's. Parameter names did best of what a registry has today, helped by a corpus that names the same thing the same way across servers, which real vendors do not always do. Skill declarations did best overall, but the corpus's lists were written with the goals, so they are close to the answer key; real skills seldom declare tools, and the eval does not send them, although the registry accepts `allowed_tools` at registration. The lesson is the kind of metadata: a list of tools that serve a goal is worth much more than overlap between tool descriptions. Showing a tool is also not the whole gap: 43 tasks failed with every expected tool shown, 13 of them among the 42 shown tasks of Phase 2's slice.
- **Action**: keep Phase 2's graph built from use, as planned. Use declared skill-to-tool links as its starting layer wherever skills declare them; the plan already follows `allowed_tools` where set. Drop model-extracted entities. Treat parameter links as a possible fallback for unseen goals, only after an agent run shows the extra tools do not raise unrequested writes. Run `replay_views.py` on every new arm, as the 2026-11-30 replay recommended.
- **Status**: recorded.

## 39. The design's call attribution loses multi-step goals; a chain rule keeps them

- **Found**: the design gives each tool call to the caller's most recent search. On the audit timeline of docs-text-arm-b ([attribution-check](../../evaluations/knowledge-graph-search/runs/2026-12-04-attribution-check/run.md)), that leaves the search stating a task's goal with 74% of the task's tools on the tuning split, and 60% on multi-step tasks, which search once per step. A chain rule keeps 95% (89% multi-step) with no calls from another task: a search also keeps the calls of the searches that follow within 15 seconds of the last event, up to five searches, and the chain ends at any 30-second idle gap. It needs a pause between tasks longer than the idle limit. The eval has none: the gap before a task's first search (median 9.1 s) overlaps the gap before a step's search (median 4.7 s), and without a pause every rule that looks past the next search leaks a third of its tools into the next task.
- **Evidence**: [attribution-check](../../evaluations/knowledge-graph-search/runs/2026-12-04-attribution-check/run.md), `attribution.json`; `scripts/brain_eval/attribution.py` and `attribution_check.py`.
- **So what**: with the design's rule, Phase 2 would remember one step of a multi-step goal and could not show what memory is for. The chain rule depends on people pausing between tasks, which real users do and the eval does not, so the eval must add a pause between tuning tasks for arm C. The thresholds come from a local model's timing; a client with slower turns or slower tools would break chains early, which costs recall but does not mix tasks. The pilot should check them on real traffic.
- **Action**: Phase 2 uses the chain rule with `BRAIN_CHAIN_GAP_SECONDS=15`, `BRAIN_CHAIN_MAX_SEARCHES=5` and `BRAIN_IDLE_SECONDS=30`. Arm C's tuning half runs with a 35-second pause between tasks (about an hour per run); the hidden half needs none, because learning is frozen then. The design doc's Learning section is updated to match.
- **Status**: decided: chain rule.

## 40. Agents' queries for one goal match weakly; memory adds little visibility

- **Found**: the agent writes its own short queries, full of the request's names and ids, so two runs of one goal often look unlike each other to the embedding model. In an arm C smoke run, the hidden query "Hooli opportunity proposal sent email" scored 0.21 against the tuning searches for the same goal. A replay of all 529 queries of docs-text-arm-b through the registry's own memory code ([memory-replay](../../evaluations/knowledge-graph-search/runs/2026-12-04-memory-replay/run.md)) shows the design's default threshold, 0.75 with two observations, returns something for 7% of the 56 seen multi-step hidden tasks and makes no missing tool visible. Chosen on the tuning split, 0.5 with one observation returns something for 54% of them, with 48% of the recalled tools ones the task expected, and makes every expected tool visible on 3 more of the 14 tasks that lacked one (0.750 to 0.804). It also returns tools for 45% of unseen-goal tasks, at precision 0.33.
- **Evidence**: [memory-replay](../../evaluations/knowledge-graph-search/runs/2026-12-04-memory-replay/run.md), `memory.json`; `scripts/brain_eval/memory_replay.py`.
- **So what**: as a way to show the agent tools it would not otherwise see, memory adds about three tasks of 56, and with about 70% of shown tasks completing, perhaps two completions: below the 0.07 run-to-run noise on that slice (finding 37). Arm C can still differ from this replay in one way the replay cannot measure: `worked_before` presents a set of tools as having worked together, which may change what the agent does with tools it already sees. In docs-text-arm-b, 13 of the 42 seen multi-step tasks that showed every tool still failed. Arm C is the test of that; a result inside the noise would mean memory, built this way, does not help this agent.
- **Action**: run arm C with `BRAIN_MIN_SCORE=0.5` and `BRAIN_INFERRED_MIN_OBS=1`, now the registry's defaults. If arm C shows nothing, the next lever is the goal key: a query is a poor stand-in for a goal, and the first search of a chain, or the set of tools a chain used, may match better.
- **Status**: decided: thresholds 0.5 and 1.

## 41. A combined graph would show every tool on two to three times as many tasks as memory, at ten times the added tools

- **Found**: a replay that merges every kind of link a registry could build, and caps the tools added per search, rescues more hidden tasks than the brain as built. With memory, `follows` (tools one search's chain led to, linked to each other), shared parameters, shared words and same-server links, the use kinds at double weight and 3 tools added per search, every expected tool is shown on 12 more of the 39 hidden tasks that lacked one, against 5 for memory alone. The mix was chosen on the tuning split, where neither learned kind sees the task's own chains. Most of the gain is on goals nobody pursued before (7 of 22, memory 2), through shared parameters; on the 56 seen multi-step tasks it rescues 4 of 14, memory 3. At 5 tools it rescues 15 and at 8, 18. The price is noise: memory adds 0.3 tools per search and a tenth of them are needed; the mix adds 3, under 2% of them needed, including half a write tool per search. Keyed on tools instead of query text, `follows` alone rescues 5 of the 14 seen multi-step tasks at 5 tools, more than memory, at 4 tools per search.
- **Evidence**: [combined-graph-replay](../../evaluations/knowledge-graph-search/runs/2026-12-04-combined-graph-replay/run.md), `scores.json`; `scripts/brain_eval/combined_graph.py`, `graph_links.combine`.
- **So what**: a graph built from metadata and use widens what search shows far more than memory does, and it reaches new goals, which memory cannot. It is also mostly noise per search, and showing a tool is not the same as the agent using it: in docs-text-arm-b, 43 tasks showed every expected tool and still failed. On the slice arm C targets, the graph adds one task over memory, so the graph's case rests on new goals and three-tool tasks (0.327 to 0.551 shown with every tool), not on repeated goals. Whether three extra, mostly irrelevant tools per search help this agent or distract it, and whether the extra write tools raise unrequested writes, only an agent run can say.
- **Action**: finish arm C's three runs first. Then build the graph core in the registry: tools, skills and servers as nodes; same-server, shared-parameter, declared skill-tool and `follows` edges; the walk adds up to 3 tools beside search results, each with its reason, with memory as the precise part. Measure it as arm D against arm B and arm C, watching unseen goals, three-tool tasks and clean completion.
- **Status**: open: needs an agent run.

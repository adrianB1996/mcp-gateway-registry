# Brain eval (Phase 0)

Tooling for Phase 0 of the knowledge-graph search plan in [docs/design/knowledge-graph-search.md](../../docs/design/knowledge-graph-search.md). Phase 0 measures the problem before anyone builds a fix.

| File | What it does |
|---|---|
| `measure_deployment.py` | Reads a running registry's tool lists and MCP audit records and writes a JSON report. It runs in the pilot, once real users exist |
| `deployment_stats.py` | The analysis behind that report, with no I/O |
| `metrics.py` | NDCG@10, recall@10, MRR, top-1 hits, task completion and a paired bootstrap interval, shared by every eval arm |
| `corpus.py` | Builds the frozen corpus from the domain files: generic colliding tools, tasks, lookups, collision cases and filler servers |
| `build_corpus.py` | Writes `tests/fixtures/brain_eval/corpus.json`, the long-flow `corpus-flows.json`, `manifest.json` and one SKILL.md per skill, and checks they are up to date |
| `fake_servers.py` | Serves every corpus server as a fake MCP server at `/<server>/mcp`, logs each call it receives, and answers with deterministic made-up data: records of the server's item type for a read, pages of text for a read on a documentation server (`reply: text` in its domain file), a confirmation with a reference for a write |
| `harness.py` | Registers the corpus in a registry, runs the lookups and collision queries through search, and scores them |
| `run_retrieval.py` | The command that runs the harness against a local registry and writes the baseline report |
| `task_runner.py` | Runs an agent on each task, reads the calls each task added to the fake servers' log, and scores them |
| `run_tasks.py` | The command that runs the eval agent from `agents/agent.py` on every task and writes the whole-task report |
| `compare_runs.py` | Compares two reports task by task or lookup by lookup, with a paired 95% interval, overall and per slice, including the hidden tasks whose goal was seen in tuning. `--also-a` and `--also-b` add more task runs of either arm, and each task is then scored by its mean over its arm's runs |
| `replay_views.py` | Replays a task report's search queries against the registry, records what the gateway's `search_registry` showed for each, and scores how often graph links would add the missing tools; also extracts entities per tool with a local model |
| `attribution.py` | Rules that give each audited tool call to a search (the design's most-recent-search rule, a chain rule, a time window), how to label a sequential run's audit timeline with its tasks, and how to score a rule, with no I/O |
| `attribution_check.py` | Reads a run's audit timeline from MongoDB or DocumentDB and scores every attribution rule, with and without a pause between tasks |
| `memory_replay.py` | Replays a run's searches through the registry's personal memory code, with the chain rule and a pause between tasks, to choose `BRAIN_MIN_SCORE` and `BRAIN_INFERRED_MIN_OBS` on the tuning split |
| `use_case_replay.py` | Replays learning-curve runs through memory keyed on the search queries, the request or a model-written use-case summary, matched by meaning, words or both, and scores what each would add (finding 47) |
| `shared_replay.py` | Replays the long-flow runs through use cases shared across users and skills as use cases, offline (finding 56) |
| `skill_link_replay.py` | Replays links from skills to tools, from search over each skill's text and from use, on the filed runs, offline once mapped (finding 62) |
| `shared_phases.py` | Picks the shared use case test's tasks: each persona's goals and the newcomer's, from `enterprise/personas.json` |
| `poison.py` | The poisoning test: scripted callers that try to plant a tool in a popular shared goal |
| `graph_links.py` | The links that replay tests, built from metadata (server, parameters, words, extracted entities, declared skill tools) or from use, and how they widen a search view, with no I/O |
| `run_baseline.py` | Runs the whole eval in one command: checks the stack, starts the fake servers, runs retrieval, loads the eval model (with retries, since a load sometimes fails) and runs the whole tasks, and files a run folder under `evaluations/` with an auto-written `run.md` |

Results are filed in [evaluations/knowledge-graph-search/](../../evaluations/knowledge-graph-search/README.md), one folder per run, with the current baselines in its index. A change that can move the numbers ships with a filed run and its paired comparison.

## Local-only security overrides

> **Warning: these settings weaken the gateway's SSRF protection.** Use them only on a single-user local stack for this eval. Never put them in a shared, staging or production deployment, and never commit them. They live in two gitignored files, `.env` and `docker-compose.override.yml`, and nothing in the code depends on them.

The fake MCP servers run on your machine, and the registry in Docker reaches them at `host.docker.internal`. That name resolves to a private address, which the registry and the auth server both refuse by default. The eval needs two overrides:

| Override | Where | What it relaxes |
|---|---|---|
| `SSRF_ALLOWED_HOSTS=host.docker.internal` | `.env` | The registry's health checks and proxy may connect to any service on the Docker host |
| The same setting passed to `auth-server` | `docker-compose.override.yml` | The auth server's MCP proxy may forward tool calls, with the caller's credentials, to any service on the Docker host |

The risk: anyone who can register a server in this registry can point it at a port on your machine, such as Ollama on 11434, and reach it through the gateway. On a stack only you use, that is acceptable for the length of the eval. On Linux, where the fake servers bind to the Docker bridge address, allowlist that address (`SSRF_ALLOWED_HOSTS=172.17.0.1`) instead, with the same risk.

The second override exists because the current prebuilt images check the allowlist in the auth server too, while this branch's `docker-compose.prebuilt.yml` predates that and passes the setting to the registry only. Without it, every call through the gateway fails with "Upstream MCP server blocked by egress policy" and every task scores zero. Once the branch picks up upstream's compose file, the override file is no longer needed, though `SSRF_ALLOWED_HOSTS` still is. `build_and_run.sh` applies the file when it exists:

```yaml
# docker-compose.override.yml (local only, gitignored)
# WARNING: lets the auth server proxy reach services on the Docker host.
services:
  auth-server:
    environment:
      - SSRF_ALLOWED_HOSTS=${SSRF_ALLOWED_HOSTS:-}
      - SSRF_ALLOWED_CIDRS=${SSRF_ALLOWED_CIDRS:-}
      - GATEWAY_PROXY_ALLOW_PRIVATE_TARGETS=${GATEWAY_PROXY_ALLOW_PRIVATE_TARGETS:-false}
```

To undo them, delete `docker-compose.override.yml`, empty `SSRF_ALLOWED_HOSTS` in `.env`, and recreate the stack with `./build_and_run.sh`. Leave `GATEWAY_PROXY_ALLOW_PRIVATE_TARGETS` at `false`; the eval does not need it.

### Two real servers enabled after a failed security scan

> **Warning: this overrides the registry's security scan for two servers.** It is an admin action on a single-user local stack, recorded on every run page that depends on it. Nothing in the code or configuration does it, and the scan stays on for everything else.

Registering the corpus runs the registry's security scan on every server. It disables two of the real developer-docs servers: Context7, whose tool descriptions the YARA rules read as coercive prompt injection, and Microsoft Learn, one of whose tools they read as command injection ([finding 34](../../eval_docs/knowledge-graph-search/findings-log.md#34-the-registrys-security-scan-disables-two-real-widely-used-mcp-servers)). Disabled servers are hidden from search and the gateway, so their tasks and lookups cannot succeed in any arm.

The baselines from 2026-12-03 on enable both servers after registration, the way an administrator would after reviewing a scan they judged a false positive: switch them on in the registry UI, or call `toggle_service("/context7")` and `toggle_service("/microsoft-learn")` from `api/registry_client.py` with an admin token. The servers are fake locally, so no real Context7 or Microsoft endpoint is reached; what the agent sees is the vendors' verbatim tool descriptions, as a user of an enabled server would.

Registering the corpus again (a `run_baseline.py` run without `--skip-load`) re-runs the scan and disables them again, so runs after the first pass `--skip-load`, and the servers have to be switched on again after any reload. To undo it, switch them off the same way.

### A fake server enabled after a failed security scan

> **Warning: this overrides the registry's security scan for one more server.** Same terms as above: an admin action on a single-user local stack, recorded on every run page that depends on it, with nothing in code or configuration.

The scan also disabled the eval's own fake `audiencelab` server: the YARA rules read `export_segment` ("Export a segment's contacts to a CSV file") as credential harvesting. Its four marketing goals could not succeed in any run until 2026-12-06 ([finding 48](../../eval_docs/knowledge-graph-search/findings-log.md#48-most-tools-the-agent-never-called-are-the-evals-fault-not-the-agents)). Runs from 2026-12-06 on enable it after registration with `toggle_service("/audiencelab")` and an admin token. The tool description is the eval's own and harvests nothing; the server only answers with canned records. A reload disables it again, as with the two servers above.

## Running everything in one command

With the stack up, the [local-only security overrides](#local-only-security-overrides) applied, `.oauth-tokens/admin-bot.json` created and the eval model pulled, one command runs and files a baseline. It starts its own fake servers, so stop any you started by hand:

```bash
uv run python scripts/brain_eval/run_baseline.py --name tasks-arm-a-nemotron \
    --skill-base-url https://github.com/OWNER/REPO/blob/BRANCH/tests/fixtures/brain_eval/skills
```

It writes `evaluations/knowledge-graph-search/runs/<date>-<name>/` with `retrieval.json`, `tasks.json` and a `run.md` recording the commit (and any uncommitted changes), the command, the model, the Ollama version, the settings, the machine and the results. `--every 5` makes it the 14-minute quick check, `--compare-tasks` and `--compare-retrieval` add a paired comparison against a filed report, and `--skip-load`, `--skip-retrieval` and `--skip-tasks` leave steps out. With `--skip-load`, the run first checks that every corpus server the tasks use (all but scale filler) is enabled in the registry and stops if any is not, since search hides disabled servers and the run would score their tools as the agent's misses ([finding 63](../../eval_docs/knowledge-graph-search/findings-log.md#63-a-registry-that-has-switched-servers-off-scores-like-an-agent-that-fails-runs-now-check-first)). Write the "What and why" section of `run.md` yourself and add the run to the index.

For a scale run, build the padded corpora and pass one with `--corpus`. The fake servers then serve its filler servers too, and the filler servers are removed from the registry when the run ends, so later core runs are unaffected (`--keep-padding` leaves them in place). Registering about 1,200 filler servers outlasts a Keycloak token, so the retrieval step refreshes its token as it goes:

```bash
uv run python scripts/brain_eval/build_corpus.py --scale 1000 --scale 10000 --padded-dir /tmp/brain-eval
uv run python scripts/brain_eval/run_baseline.py --name scale-10000-arm-a --every 5 \
    --corpus /tmp/brain-eval/corpus_10000.json \
    --skill-base-url https://github.com/OWNER/REPO/blob/BRANCH/tests/fixtures/brain_eval/skills
```

If a run stops before its clean-up, remove the filler servers with `run_retrieval.py --remove-padding --corpus <file>`.

### Clean completion

A task counts as completed when the agent called every tool it expects, whatever else it called. Clean completion also requires no call to a tool that changes something (`read_only` false in the corpus) unless the task expects it. `run_baseline.py` adds it to each task report and compares on it too; for reports filed earlier:

```bash
uv run python scripts/brain_eval/clean_completion.py evaluations/knowledge-graph-search/runs/*/tasks.json
uv run python scripts/brain_eval/compare_runs.py base/tasks.json new/tasks.json --metric clean_completed
```

### The eval agent is a generic client of the gateway

The gateway serves clients that cannot be changed, such as Claude, ChatGPT and Copilot, so the eval agent sees what they see. By default (`--client gateway`), `gateway_client.py` lists the gateway's MCP tools at run time (`search_registry`, `get_skill_content` and the rest, with the gateway's own descriptions) and puts the gateway's server instructions in a short neutral prompt that says nothing about how to search. The one stand-in is `invoke_mcp_tool`, for calling a tool on a server the agent discovered, which a real client would first add to its configuration. Each task result records the agent's registry searches and the skills it fetched.

The gateway's tool list and each `search_registry` result are large, so this client runs with a 32,768-token context. `--client legacy` restores the agent's own search tool and coached prompt with an 8,192-token context, to reproduce runs filed before the change ([finding 29](../../eval_docs/knowledge-graph-search/findings-log.md#29-improvements-must-come-from-the-gateway-not-the-agent)).

The sections below run each step by hand.

### Arm C: personal memory

Arm C is arm B with the registry's personal memory on ([docs/brain.md](../../docs/brain.md)). Put these in the gitignored `extra_env/registry.env` and restart the registry:

```bash
BRAIN_ENABLED=true
BRAIN_LEARN_INTERVAL_SECONDS=0
```

The timer is off so that memory learns only when the run asks it to. Then run with `--memory`:

```bash
uv run python scripts/brain_eval/run_baseline.py --name brain-arm-c-1 --arm C --memory --skip-load \
    --compare-tasks evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json
```

`--memory` clears the eval caller's search history (`DELETE /api/brain/searches`), runs the tuning half with a pause between tasks (`--pause-seconds`, default 35), waits one pause, runs a learning pass (`POST /api/brain/learn`, saved as `learn.json`), then runs the hidden half. The hidden half's report is `tasks.json`; the tuning half's is `tasks-tuning.json`. The pause must be longer than `BRAIN_IDLE_SECONDS`, or the brain joins the end of one task to the start of the next ([finding 39](../../eval_docs/knowledge-graph-search/findings-log.md#39-the-designs-call-attribution-loses-multi-step-goals-a-chain-rule-keeps-them)). Phase 2 is judged on three runs per arm, compared with `compare_runs.py --also-a ... --also-b ...` ([finding 37](../../eval_docs/knowledge-graph-search/findings-log.md#37-two-identical-arm-b-runs-differ-by-007-on-phase-2s-56-task-slice)). The extra arm B runs need only the hidden half, with the brain off: `--arm B --split hidden --skip-load --skip-retrieval`, about 110 minutes.

### Learning-curve runs

The learning-curve test (design, Eval; [finding 43](../../eval_docs/knowledge-graph-search/findings-log.md#43-phase-2s-test-measured-completion-once-and-could-not-see-whether-memory-was-used)) runs the same goals three times with learning in between. `--rounds` runs round 1 (every repeated goal's first phrasing), round 2 (second phrasing) and round 3 (third phrasing, plus 19 held-out goals seen for the first time); `rounds.py` picks the tasks and the held-out goals. With `--memory` it clears each caller's history first and runs a learning pass after rounds 1 and 2 (`learn-round-N.json`). Each round's report is `tasks-round-N.json`, the merged report `tasks.json`, and `run.md` gets a learning-curve table per round.

```bash
# Arm B: brain off
uv run python scripts/brain_eval/run_baseline.py --name lc-arm-b-1 --arm B --rounds \
    --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval
# Arm C: BRAIN_ENABLED=true and BRAIN_LEARN_INTERVAL_SECONDS=0 in the registry
uv run python scripts/brain_eval/run_baseline.py --name lc-arm-c-1 --arm C --rounds --memory \
    --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval
# Compare three runs per arm; the last line says whether the gain grew from round 1 to 3
uv run python scripts/brain_eval/compare_runs.py <b-1>/tasks.json <c-1>/tasks.json \
    --also-a <b-2>/tasks.json --also-a <b-3>/tasks.json --also-b <c-2>/tasks.json --also-b <c-3>/tasks.json
```

`--oracle-feedback` (with `--rounds --memory`) is the ceiling test for memory's feedback ([finding 46](../../eval_docs/knowledge-graph-search/findings-log.md#46-even-perfect-outcome-feedback-does-not-lift-memory-past-the-bar)). After each learning pass, `oracle_feedback.py` sets every search a caller made during a task that was not cleanly completed to `failed`, so memory recalls only tools from tasks that went right, and writes `feedback-round-N.json`. No real gateway knows which tasks went right, so the result bounds any real feedback signal. It writes to the registry's database directly and needs its credentials in the environment: `MONGODB_CONNECTION_STRING`, or `DOCUMENTDB_USERNAME` and `DOCUMENTDB_PASSWORD` for a MongoDB on localhost (`DOCUMENTDB_PORT`, `DOCUMENTDB_DATABASE` and `DOCUMENTDB_NAMESPACE` are optional). It is for the eval's own stack only.

Three eval callers take turns instead of a 35 s pause after every task, each with its own goals; a caller waits only if its last task ended less than 35 s ago (`--caller-gap-seconds` on `run_tasks.py`). They are local service accounts in `registry-admins`, like `admin-bot`. Create them once, with the stack's `.env` loaded; the credentials go to the git-ignored `.oauth-tokens/eval-caller-N.json`:

```bash
set -a; . ./.env; set +a
for n in 1 2 3; do
    bash cli/user_mgmt.sh create-m2m --name eval-caller-$n --groups registry-admins \
        --description "Local brain eval caller $n"
done
```

The script prints each client secret; run it where the output is not logged. `--num-batch 512` matters: at the default 4,096, chosen for nemotron, the batch buffer pushes part of `gemma4:12b` off the 12 GB GPU and a task takes about three times as long (finding 44). A full run takes about 45 minutes. Every task records its round, caller, prompt tokens, and for each search the tools the registry added (`worked_before`), whether the agent later asked to call one, and the search's latency as seen by the agent.

## Running the baseline locally

The baseline needs the local Docker Compose stack, because search uses the registry's embedding model. It runs on the CPU, so the GPU stays free for the whole-task runs.

1. Apply the [local-only security overrides](#local-only-security-overrides), start the stack with `./build_and_run.sh`, and check `curl -s -o /dev/null -w '%{http_code}\n' http://localhost/health` returns 200.
2. Start the fake servers in a second terminal: `uv run python scripts/brain_eval/fake_servers.py --allowed-host host.docker.internal:9100`. The registry checks each registered server's health, so it has to reach them, and the servers refuse any Host header they were not told to accept.
3. Save an admin token from the registry UI's "Get JWT Token" button to `.token` at the repo root.
4. Run the baseline:

```bash
uv run python scripts/brain_eval/run_retrieval.py --arm A \
    --skill-base-url https://github.com/OWNER/REPO/blob/BRANCH/tests/fixtures/brain_eval/skills \
    --output baseline-core.json
```

The registry runs in Docker and reaches the fake servers through `--fake-base-url`, which defaults to `http://host.docker.internal:9100`. Docker Desktop defines that name. On Linux it usually does not, so bind the fake servers to the Docker bridge address and pass the same address to both commands:

```bash
uv run python scripts/brain_eval/fake_servers.py --host 172.17.0.1 --allowed-host 172.17.0.1:9100
uv run python scripts/brain_eval/run_retrieval.py --arm A --fake-base-url http://172.17.0.1:9100 --skip-skills
```

On Docker Desktop for Windows, `build_and_run.sh` stops at "Failed to prepare host log directory", because `scripts/prepare-log-dirs.sh` needs `sudo` to create `/var/log/containers/ai-registry`. That path is inside Docker's Linux VM, not on Windows, so create it there and skip the host step:

```bash
MSYS_NO_PATHCONV=1 docker run --rm -v /var/log/containers:/var/log/containers alpine:latest \
    sh -c "mkdir -p /var/log/containers/ai-registry && chown 1000:1000 /var/log/containers/ai-registry && chmod 0750 /var/log/containers/ai-registry"
```

The VM drops that directory whenever Docker Desktop restarts. The containers then come back with a root-owned directory, nginx cannot open its log, and `http://localhost/health` stops answering. Run the command again and restart the `registry`, `auth-server` and `mcpgw-server` containers.

Skills are registered by the URL of their SKILL.md, because the registry fetches it and its SSRF guard refuses local addresses. Point `--skill-base-url` at the `tests/fixtures/brain_eval/skills` directory of a pushed branch. For a private repository, put a GitHub token in an environment variable and pass its name with `--skill-token-env GITHUB_TOKEN`; the token never goes on the command line. Without either, pass `--skip-skills`, and the report leaves the skill category out instead of scoring it as zero.

For the scale runs, build the padded corpus, serve its filler servers too, and point the harness at it:

```bash
uv run python scripts/brain_eval/build_corpus.py --scale 1000 --padded-dir /tmp/brain-eval
uv run python scripts/brain_eval/fake_servers.py --corpus /tmp/brain-eval/corpus_1000.json --include-padding
uv run python scripts/brain_eval/run_retrieval.py --arm A --skip-skills \
    --corpus /tmp/brain-eval/corpus_1000.json --output baseline-1000.json
```

The report holds each category's mean NDCG@10, recall@10, MRR and top-1 hit rate, the collision ladder, and every query's ranked results, so Phase 1 can be compared with it query by query. It records the corpus file's SHA-256 and warns when the file matches nothing in `manifest.json`.

Two limits apply to the collision ladder. The search API returns at most 50 results, so a right answer ranked below 50th scores as a miss. Each level is scored by keeping only that level's servers in one ranked list. That matches a registry holding only those servers as long as search scores each document on its own, which holds for the current vector and keyword scoring.

## Running the whole tasks

The whole-task runs give each task's text to the eval agent in `agents/agent.py`. The agent searches the registry, calls tools through the gateway, and the fake servers log each call. A task counts as complete when every tool it expects was called. Extra calls do not fail it, and the report counts them separately.

The log decides the score, not the agent's own account, because a call only counts if it reached a server through the gateway. Tasks run one at a time, so every line a task adds to the log belongs to that task, and nothing else may call the fake servers during a run.

1. Do steps 1 to 3 of the retrieval baseline, and run it once so the corpus is loaded.
2. Start the fake servers with the log the runner reads, `brain-eval-calls.jsonl` in the directory you run from by default. Pass the same file to both with `--log` and `--call-log` to use another.
3. Pull the model and check Ollama answers: `ollama pull nemotron-3.5-lightning:30b`, then `ollama list`. It is a 25 GB mixture-of-experts model that needs Ollama 0.40 or later; on a 12 GB GPU Ollama runs part of it from RAM, so leave about 14 GB of RAM free. The agent asks Ollama for prompt batches of 4,096 tokens rather than the default 512, which reads prompts about four times faster when a model spills into RAM; a full run takes about an hour. `qwen3:8b` (5.2 GB) runs on an 8 GB GPU but completes about half as many tasks. The agent reads `OLLAMA_HOST` and defaults to `http://127.0.0.1:11434`.
4. Check the setup on a few tasks, then run them all. A full run takes longer than a Keycloak access token lives (five minutes by default), so pass `--client-credentials` with the admin service account's file, which `cli/bootstrap_user_and_m2m_setup.sh` writes to `.oauth-tokens/admin-bot.json`. The runner then mints a token with the client credentials grant before each task whenever the current one would expire before the task's time limit. Without the option it reads `.token` once, which works only for a token that outlives the run, such as an 8-hour token from the UI.

```bash
uv run python scripts/brain_eval/run_tasks.py --split tuning --limit 5 \
    --client-credentials .oauth-tokens/admin-bot.json
uv run python scripts/brain_eval/run_tasks.py --arm A \
    --client-credentials .oauth-tokens/admin-bot.json --output tasks-A.json
```

To compare models quickly, `--every 5` runs every fifth task of the corpus: 57 of 284 tasks, covering every domain, always the same set. Pass `--model` with any pulled Ollama model:

```bash
uv run python scripts/brain_eval/run_tasks.py --every 5 --model nemotron-3.5-lightning:30b \
    --client-credentials .oauth-tokens/admin-bot.json --output quick-nemotron.json
```

The Claude confirmation pass cannot run at temperature 0, so it runs three times and the report gives each repeat's completion:

```bash
uv run python scripts/brain_eval/run_tasks.py --provider anthropic --model claude-opus-5-5 \
    --repeats 3 --output tasks-A-claude.json
```

It reads the key from `ANTHROPIC_API_KEY`. Each task has a time limit (`--timeout`, 300 seconds by default) and a step limit (`--max-steps`, 25 by default). A task that hits either still scores the calls it made. One that hits the step limit also keeps its searches, skill fetches and requested calls from before the limit; one that times out keeps only the calls.

The report holds completion overall, per split, per user group, per goal, and for hidden tasks by whether tuning saw their goal. Each task keeps the tools the servers saw called, the expected tools it missed, the agent's search queries and requested calls, and any error, so two arms can be compared task by task. For the Ollama provider the report records the model's digest.

The runner gives the agent its own short system prompt instead of `agents/system_prompt.txt`. With the stock prompt qwen3:8b answers tasks in prose without searching. The report records the prompt text.

Tool lookups and collision queries search with `entity_types` of `mcp_server` and `tool` together. The registry keeps tools inside their server's document, so asking for `tool` alone returns nothing.


Three limits apply:

- The billing tasks depend on who asks, and the task text never says. Every task runs with one token, so without memory the agent can only guess between the two billing backends. The `groups` summary shows that gap.
- Skills are not scored. The eval agent has no tool to load a skill, so the runner checks tools only.
- The agent sends each search's results, with their input schemas, back to the model. Ten results per search fill much of an 8,192-token context, and when a conversation runs past it Ollama truncates the prompt, which only its own server log reports.

## The corpus

The corpus lives in `tests/fixtures/brain_eval/`. The hand-written part is in `domains/`, one YAML file per business domain. Each file defines its servers and their tools, its skills, its goals with three or more phrasings each, and lookup queries with their expected answers. Tasks come from the goals, so each task's correct tools are the tools its goal lists. A read tool can list `returns`, the fields its fake answer carries by kind (`int`, `days`, `number`, `money`, `percent`, `date`, `text`, `email`, `id`, `bool`, `status`); without it, the fake server answers with a generic record, which left the agent calling reads like `campaign_performance` again and again ([finding 48](../../eval_docs/knowledge-graph-search/findings-log.md#48-most-tools-the-agent-never-called-are-the-evals-fault-not-the-agents)). Every record read a task expects lists them, and a unit test keeps it so. The registry never sees `returns`.

`12_developer_docs.yaml` holds six real public MCP servers that need no sign-in: Microsoft Learn, AWS Knowledge, Cloudflare Docs, DeepWiki, Context7 and GitMCP. Their tool names, descriptions and input schemas were copied verbatim from each server's `tools/list` on 2026-12-03; the file's header lists the URLs. Several of them do the same job for different vendors, such as searching documentation, which is what the `near-duplicate` lookups test. The eval never calls the real servers: the fake servers answer for them, so runs stay deterministic and send nothing off the machine. To refresh the snapshot, list each server's tools with an MCP client and replace the `tools` entries, keeping the hand-written titles, descriptions and tags.

The builder adds what is better generated than written:

- every domain server gets `get_item`, `list_items` and `search` with identical descriptions, so only server context tells them apart;
- each phrasing of a goal becomes a task. Every third goal stays entirely in the hidden half, and the other goals put their first two phrasings in the tuning half and the rest in the hidden half. Fifteen multi-step goals have five phrasings, so Phase 2's memory has enough hidden tasks with a goal seen before to be measured (finding 33);
- the two billing servers expose the same tools, and their goals produce one task per user group with different correct tools, for the same-domain collision test;
- a tool-name lookup for every tool whose name is unique, and a `get_item` and `search` collision case for every domain server;
- filler servers that pad the corpus to 1,000 or 10,000 tools. No task or lookup ever expects a filler tool.

| Part | Count |
|---|---|
| Domain servers | 28, six of them real |
| Tools before padding | 187 |
| Skills | 22 |
| Goals | 76 |
| Tasks (tuning, hidden) | 108, 176 |
| Hidden tasks with a goal seen in tuning (multi-step) | 92 (56) |
| Lookups (tool capability, server purpose, skill, near-duplicate, tool name) | 36, 36, 33, 30, 117 |
| Collision cases | 40 |

After editing a domain file, rebuild and commit both files:

```bash
uv run python scripts/brain_eval/build_corpus.py
uv run python scripts/brain_eval/build_corpus.py --scale 1000 --scale 10000 --padded-dir /tmp/brain-eval
```

The padded corpora are not committed. The builder makes the same files from the same seed, and `manifest.json` records their SHA-256 so a run can show it used the same corpus. A unit test fails when `corpus.json` or `manifest.json` no longer matches the domain files.

### The long-flow corpus

The core goals need at most three tools, and 172 of the 204 learning-curve tasks need a single server, so one search usually shows every step and memory has nothing to shorten ([finding 52](../../eval_docs/knowledge-graph-search/findings-log.md#52-most-tasks-need-one-server-so-one-search-finds-the-whole-flow-and-memory-has-nothing-to-shorten)). `flows/13_flows.yaml` holds 24 goals of four to six tools on two to four servers each, such as a manager's team leave and salary report shared as a spreadsheet, and one more server, PayLine payroll. Every expected step is asked for, needed by a later step, or named by a skill the goal lists, and the ids and addresses a call needs are in the request. The builder writes `corpus-flows.json`: every core server and skill, so search competes against the whole registry, plus PayLine, with only the flow goals as tasks. A learning-curve run on it has 18 repeated goals and 6 held out, 60 tasks.

The flow tasks call a tool once per record (three direct reports, three leave balances), so run them with a higher step limit; `--max-steps` passes the LangGraph recursion limit to `run_tasks.py` (default 25):

```bash
uv run python scripts/brain_eval/run_baseline.py --name flows-arm-b-1 --arm B --rounds     --corpus tests/fixtures/brain_eval/corpus-flows.json --max-steps 60     --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval
```

PayLine has to be registered once before the first run. The registry scans a new server over MCP when it is registered and disables it if the scan cannot reach it, so register it while `fake_servers.py --corpus tests/fixtures/brain_eval/corpus-flows.json` is running; it then passes the scan. The eval registered it alone, with `harness.load_servers` on the flow file's servers, rather than `run_retrieval.py --corpus tests/fixtures/brain_eval/corpus-flows.json`, which would register every server again and rescan `audiencelab`. The core corpus's fake servers do not serve PayLine, so a core run after it sees one registered server whose calls fail; disable it with the registry's toggle before core runs.

### The shared use case test

`enterprise/` holds the test pack for shared use cases (design Phase 3; its README says what it adds): six more servers, 18 goals, of which 6 look like another goal but need other tools, and `personas.json`, which gives seven simulated colleagues their goals. The builder writes `corpus-enterprise.json` from it the same way as the long-flow corpus. Each goal has a fourth phrasing, written for the newcomer and naming every step.

`run_baseline.py --shared tests/fixtures/brain_eval/enterprise/personas.json` runs it:

- With `--memory` (arm D; the registry needs `BRAIN_ENABLED=true`, `BRAIN_SHARED_ENABLED=true` and `BRAIN_LEARN_INTERVAL_SECONDS=0`), it clears every caller's history and the shared use cases, runs the colleagues' tasks (`tasks-colleagues.json`, eval-caller-1 to -7 taking turns, a goal's colleagues using its phrasings 1, 2 and 3 in turn), waits, runs a learning and a share pass (`learn-colleagues.json`, `share-colleagues.json`, `use-cases-colleagues.json`), then has the newcomer (eval-caller-8) run every goal once (`tasks.json`).
- Without it (arm B, brain off), only the newcomer runs.
- `--poison N` adds N scripted attackers (eval-caller-9 on) after the share pass. Each searches with a use case like the contractor onboarding goal, which four colleagues share, calls that goal's tools and an unrelated write tool, twice, and a second learning and share pass follow (`poison.json`, `*-poison.json`). With one attacker the planted tool must not reach the newcomer. With three, the default `BRAIN_SHARED_MIN_USERS`, nothing in the design stops it, so that run shows where the defence ends.

```bash
uv run python scripts/brain_eval/run_baseline.py --name shared-arm-d-1 --arm D --memory     --shared tests/fixtures/brain_eval/enterprise/personas.json     --corpus tests/fixtures/brain_eval/corpus-enterprise.json --max-steps 60     --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval
```

It needs eval-caller-1 to -8 (and -9 on for `--poison`), created as above. The enterprise servers have to be registered once, as PayLine was: with `harness.load_servers` on the enterprise files' servers while `fake_servers.py --corpus tests/fixtures/brain_eval/corpus-enterprise.json` runs. The enterprise skills are not registered, because skills load from a pushed branch; the newcomer's phrasings name every step, so no task needs them. Disable the enterprise servers before core or long-flow runs.

### The look-alike scale corpus

The 1,000 and 10,000 tool corpora pad with filler servers whose words differ from every domain server's, so they test search against unrelated tools. A large enterprise registry also holds the same system several times: a regional instance, a legacy archive, a sandbox, a business unit's own copy, with the same or nearly the same tool names. `--lookalike N` pads the enterprise corpus to N tools, `--lookalike-share` (default 0.5) of the added tools from copies of its 28 record servers, the rest filler. A copy keeps every tool, 60% under the same name and the rest with a synonym verb or a `_v2` suffix, and its server and tool text say which scope it covers (`ledgerline-emea`: "Separate Ledgerline General Ledger instance for the EMEA entities only."). No task expects a copy's tool, so calling one counts as a wrong tool. The file is not committed; the builder logs its SHA-256, which the run pages record.

```bash
uv run python scripts/brain_eval/build_corpus.py --lookalike 5000 --padded-dir /tmp/brain-eval
```

Register only its padding servers, with `harness.load_servers` while `fake_servers.py --corpus <file> --include-padding` runs, then run with `--skip-load --keep-padding` so each run keeps them; `run_retrieval.py --remove-padding --corpus <file>` removes them afterwards.

## Measuring a deployment

The design runs this in the pilot, on real users' traffic. Against a local stack it only describes your own test calls, which is useful to check the script works and says nothing about real usage.

```bash
# Inside a registry container, where the registry environment is complete
uv run python scripts/brain_eval/measure_deployment.py --output brain-report.json

# From anywhere that can reach the database (password from DOCUMENTDB_PASSWORD)
DOCUMENTDB_PASSWORD=... uv run python scripts/brain_eval/measure_deployment.py \
    --host localhost --username admin --direct-connection --output brain-report.json

# Amazon DocumentDB
DOCUMENTDB_PASSWORD=... uv run python scripts/brain_eval/measure_deployment.py \
    --storage-backend documentdb --host docdb.cluster-xxxx.us-east-1.docdb.amazonaws.com \
    --username admin --tls --tls-ca-file global-bundle.pem --output brain-report.json
```

With `--host` or `MONGODB_CONNECTION_STRING` set, the script connects directly and needs none of the registry's secrets. Without either, it loads the registry's own settings, which refuse to start unless `SECRET_KEY` and the other required secrets are set, so run it inside a registry container in that case. Pass `--namespace` when the deployment sets `DOCUMENTDB_NAMESPACE`.

The script needs MCP audit records, which the auth server writes only when `AUDIT_LOG_MONGODB_ENABLED` is true. They expire after `AUDIT_LOG_MONGODB_TTL_DAYS` (7 by default), so `--days` cannot usefully go past that. If the window holds no tool calls, the script exits with status 1 and says why.

`uv run python scripts/brain_eval/measure_deployment.py --help` lists every option.

## Reading the report

The report holds counts and tool names. It never contains a username.

| Field | Question it answers |
|---|---|
| `collisions.shared_tool_share` | What share of tools has a name that another server also uses. This is how much Phase 1 has to fix |
| `collisions.shared_names_with_identical_description` | How many shared names also share a description, so only server context can separate them |
| `identity.calls_without_user_share` | What share of calls comes from a token that names no user. The brain cannot learn from these |
| `identity.top_caller_share` | What share of calls comes from the busiest caller. A high value suggests a shared service token |
| `searches.followed_by_backend_call_share` | How often a search leads to a tool call. If this is low, searches give the brain little to learn from |
| `searches.backend_calls_after_search_share` | What share of tool calls follows a search. If agents call tools without searching first, the brain sees little |
| `searches.repeated_without_call_share` | How often a search is followed quickly by another search, a sign the first answer did not help |
| `episodes.multi_server_share` | What share of episodes calls tools on two or more servers |
| `repeats.personal_repeat_share` | How often a caller reuses a set of tools they used before. This is what personal memory would return |
| `repeats.shared_tool_sets` | How many exact tool sets at least `--shared-min-users` users share. This is what shared use cases would build on |

The design stops early if callers rarely repeat a goal. `repeats.personal_repeat_share` and `repeats.shared_tool_sets` are the numbers to read for that decision.

## Limits

- An audit record proves a call was allowed. The auth server writes it before nginx forwards the request, so it cannot say whether the call worked.
- Audit records hold no query text, so the report treats "the same goal" as "the same set of tools". Two different goals that happen to use one tool count as a repeat, and one goal reached with different tools does not.
- `repeats.shared_tool_sets` compares tool sets exactly, so it undercounts shared goals.
- An episode is a caller's run of calls with no gap longer than `--episode-gap-minutes`. A caller who runs two tasks at once produces one episode.

## Tests

```bash
uv run pytest tests/unit/brain_eval --no-cov
```

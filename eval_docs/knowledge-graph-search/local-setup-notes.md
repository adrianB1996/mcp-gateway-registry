# Local setup notes: knowledge-graph search eval

What it took to run the eval on the local machine, beyond [scripts/brain_eval/README.md](../../scripts/brain_eval/README.md). The machine: Windows 11, Docker Desktop, RTX 4070 12 GB, Intel i5-14400F, 32 GB RAM.

## Security overrides

> **Warning: these weaken the gateway's SSRF protection.** They exist only for a single-user local stack running this eval. Never use them in a shared, staging or production deployment, and never commit them. Both live in gitignored files, and no code depends on them.

| Override | Where | What it relaxes | Undo |
|---|---|---|---|
| `SSRF_ALLOWED_HOSTS=host.docker.internal` | `.env` | The registry's health checks and proxy may connect to any service on the Docker host | Empty the value and recreate the stack |
| The same setting passed to `auth-server` | Upstream `docker-compose.yml` passes it through from `.env` (the Phase 0 branch needed `docker-compose.override.yml`, now retired) | The auth server's MCP proxy may forward tool calls, with the caller's credentials, to any service on the Docker host | Empty the `.env` value and recreate the stack |

Why: the fake MCP servers run on the host, and `host.docker.internal` resolves to a private address. The risk: anyone who can register a server can point it at a port on the machine, such as Ollama on 11434. The override file was needed only because the Phase 0 branch's compose file was older than the prebuilt images; on the Phase 1 base, merged with upstream `main`, it is retired. See [finding 5](findings-log.md#5-security-the-eval-needs-the-ssrf-guard-relaxed-locally).

## Windows and Docker Desktop

| Problem | Symptom | Fix |
|---|---|---|
| `scripts/prepare-log-dirs.sh` needs `sudo` | `build_and_run.sh` stops at "Failed to prepare host log directory" | Create `/var/log/containers/ai-registry` inside Docker's VM, owned by 1000:1000; the README has the command. A local copy of the script with that step skipped, `build_and_run.local.sh`, is excluded through `.git/info/exclude`. Docker's VM recreates the folder owned by root after the computer restarts: nginx then cannot open its access log, rejects every config, and the registry's port 80 returns nothing. Rerun the README's command and restart the registry |
| The VM drops that directory when Docker Desktop restarts | `http://localhost/health` stops answering; nginx rejects its config because it cannot open its log | Recreate the directory and restart `registry`, `auth-server` and `mcpgw-server` |
| `python3` in Git Bash is the Microsoft Store stub | `build_and_run.sh` cannot generate secrets | Pre-fill `SECRET_KEY`, `AUTH_SERVER_NGINX_MARKER_SECRET`, `DOCUMENTDB_PASSWORD`, `METRICS_KEY_PEPPER` and `OPENBAO_TOKEN` in `.env` |
| `jq` missing | The Keycloak setup scripts fail | `winget install jqlang.jq` |
| `uv` missing (the pip package has no binary) | Nothing runs | `winget install astral-sh.uv`, then `uv python install 3.14` |
| `core.autocrlf=true` | Corpus hashes and shell scripts break, and the local image build fails reading `uv.lock` | `.gitattributes` for the fixtures; for a local build, check the worktree out with LF (`git -c core.autocrlf=false checkout` of the unmodified files) ([finding 4](findings-log.md#4-windows-line-endings-broke-the-corpus-hashes), [finding 15](findings-log.md#15-the-full-test-suite-passes-on-linux-not-on-windows), [finding 20](findings-log.md#20-a-windows-checkout-cannot-build-the-images)) |
| An expired Hugging Face token is cached | The embeddings model download fails with 401 for a public model | `HF_HUB_DISABLE_IMPLICIT_TOKEN=1` for the download |
| Building locally (without `--prebuilt`) runs `npm install` and `npm run build` on the host first | With Node 20.13 the frontend build fails: Vite 8 needs Node 20.19 or later, and the Windows `rolldown` binary is missing | Skip the host step: `docker/Dockerfile.registry` builds the frontend itself in a `node:26` stage, and `.dockerignore` excludes `frontend/node_modules`. The local script copy skips it |
| `[::1]:80` belongs to WSL's relay | Usually harmless; `localhost` works once nginx is up | Use `127.0.0.1` when checking |

## Ollama

- Ollama 0.40 or later is needed for `nemotron-3.5-lightning` and `inkling-2-mini`.
- A model left loaded holds RAM (`llama-server` held 8.5 GB); `ollama stop <model>` before switching.
- Loading the model sometimes fails with status `0xc0000409` ("CUDA error: shared object initialization failed" in Ollama's `server.log`); the next load works. `run_baseline.py` loads the model with retries before the tasks, so this no longer costs a task ([finding 23](findings-log.md#23-llama-server-sometimes-fails-to-load-the-model)).
- Use `uv run --frozen`: a plain `uv run` re-resolves and removes the `exclude-newer` cutoff from `uv.lock`.
- Grafana and Prometheus are not needed for the eval; stopping them frees memory.

## Running the full test suite on Windows

Run it in a Linux container that shares MongoDB's network, with the virtual environment kept in Docker volumes so later runs start in seconds:

```bash
docker run --rm --network container:mcp-mongodb -v "<worktree>:/app" -w /app \
    -v brain-eval-test-venv:/opt/venv -v brain-eval-uv-cache:/opt/uvcache \
    -e UV_PROJECT_ENVIRONMENT=/opt/venv -e UV_LINK_MODE=copy -e UV_CACHE_DIR=/opt/uvcache \
    ghcr.io/astral-sh/uv:python3.14-bookworm-slim \
    sh -c "apt-get update -qq && apt-get install -y -qq git bash build-essential curl && \
           uv sync --frozen && uv run --frozen pytest tests/ -n 8 --no-cov"
```

`build-essential` is needed because `yara-python` has no wheel for this image. Shell scripts from a Windows checkout need LF conversion first.

#!/usr/bin/env python3
"""Run the whole eval in one command and file it under evaluations/.

Checks the stack is ready, starts the fake MCP servers, loads the corpus,
runs the retrieval lookups, loads the eval model (retrying a failed load), runs
the whole tasks, stops the fake servers, and
writes a run folder with both reports and a ``run.md`` that records how the
run was produced: the commit and whether the tree had uncommitted changes, the
command, the model and its digest, the Ollama version, the settings, the
machine and the results. With ``--compare-tasks`` or ``--compare-retrieval`` it
also adds a paired comparison against a filed baseline.

The two runners stay usable on their own; this script calls them as
subprocesses, so a run here is the same as running them by hand.

Before running: the local stack is up with the local-only SSRF overrides,
``.oauth-tokens/admin-bot.json`` exists (``cli/bootstrap_user_and_m2m_setup.sh``),
the eval model is pulled in Ollama, and nothing else listens on port 9100.

Usage:
    # Full baseline: retrieval plus all 222 tasks, about an hour
    uv run python scripts/brain_eval/run_baseline.py --name tasks-arm-a-nemotron \\
        --skill-base-url https://github.com/OWNER/REPO/blob/BRANCH/tests/fixtures/brain_eval/skills

    # Quick check of a change against the filed quick baseline, about 12 minutes
    uv run python scripts/brain_eval/run_baseline.py --name quick-improved-search --arm B \\
        --every 5 --skip-load --skip-skills \\
        --compare-tasks evaluations/knowledge-graph-search/runs/2026-11-29-nemotron-num-batch/report.json
"""

import argparse
import asyncio
import json
import logging
import os
import platform
import shlex
import subprocess  # nosec B404 - runs only the hardcoded brain_eval scripts, git and nvidia-smi
import sys
import tempfile
import time
from datetime import date
from pathlib import Path
from typing import Any

import httpx

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from brain_eval.auth import TokenSource, load_client_credentials  # noqa: E402
from brain_eval.build_corpus import CORPUS_FILE, MANIFEST_FILE  # noqa: E402
from brain_eval.clean_completion import CLEAN_METRIC, add_clean_completion  # noqa: E402
from brain_eval.compare_runs import compare, format_comparison, run_label  # noqa: E402
from brain_eval.fake_servers import load_corpus  # noqa: E402
from brain_eval.harness import disabled_servers  # noqa: E402
from brain_eval.oracle_feedback import (  # noqa: E402
    caller_name,
    failed_windows,
    mark_failed,
    mongo_uri,
    searches_collection_name,
)
from brain_eval.rounds import ROUNDS, round_measures  # noqa: E402
from brain_eval.run_retrieval import _client as registry_client  # noqa: E402
from brain_eval.run_retrieval import corpus_hash
from brain_eval.run_tasks import (  # noqa: E402
    CLIENTS,
    DEFAULT_CLIENT,
    DEFAULT_MAX_STEPS,
    DEFAULT_MODEL,
    DEFAULT_NUM_CTX,
    load_eval_agent,
)
from brain_eval.task_runner import TaskResult, build_report  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

BRAIN_EVAL_DIR: Path = _SCRIPTS_DIR / "brain_eval"
DEFAULT_RUNS_DIR: Path = _REPO_ROOT / "evaluations" / "knowledge-graph-search" / "runs"
DEFAULT_CREDENTIALS: Path = _REPO_ROOT / ".oauth-tokens" / "admin-bot.json"
DEFAULT_REGISTRY_URL: str = "http://localhost"
DEFAULT_FAKE_BASE_URL: str = "http://host.docker.internal:9100"
DEFAULT_ALLOWED_HOST: str = "host.docker.internal:9100"
FAKE_PORT: int = 9100
FAKE_PROBE_SERVER: str = "ledgerline"
FAKE_START_SECONDS: int = 90
DEFAULT_TASK_TIMEOUT: int = 240
RETRIEVAL_TIMEOUT_SECONDS: int = 3600
# Removing about 1,200 filler servers after a 10,000-tool run.
REMOVE_PADDING_TIMEOUT_SECONDS: int = 3600
TASKS_TIMEOUT_SECONDS: int = 12 * 3600
PROBE_TIMEOUT_SECONDS: float = 5.0
WARMUP_ATTEMPTS: int = 3
# Loading a 25 GB model mostly into RAM takes about a minute; allow for a slow disk.
WARMUP_TIMEOUT_SECONDS: float = 300.0
WARMUP_PROMPT: str = "Reply with OK."
GIT_TIMEOUT_SECONDS: int = 10
GPU_QUERY_TIMEOUT_SECONDS: int = 10
DOCKER_TIMEOUT_SECONDS: int = 15
# Compose services whose code a run measures; their image ids go in run.md.
STACK_SERVICES: tuple[str, ...] = ("registry", "auth-server", "mcpgw-server")
# Comparisons on these metrics are headed by kind alone; others name the metric.
DEFAULT_COMPARISON_METRICS: tuple[str, ...] = ("completed", "ndcg")
# Arm C: idle seconds between tuning tasks, longer than the registry's
# BRAIN_IDLE_SECONDS (30) so the brain does not join two tasks (finding 39).
DEFAULT_MEMORY_PAUSE_SECONDS: float = 35.0
BRAIN_TIMEOUT_SECONDS: float = 300.0
# Learning-curve runs: the three local eval callers, each a service account in
# registry-admins like admin-bot (scripts/brain_eval/README.md says how to create them).
DEFAULT_CALLERS: tuple[Path, ...] = tuple(
    _REPO_ROOT / ".oauth-tokens" / f"eval-caller-{n}.json" for n in (1, 2, 3)
)
# Shared use case test: one caller per persona plus the newcomer (eval-caller-1 to -8),
# and the attackers of the poisoning test after them (eval-caller-9 on).
SHARED_CALLERS: int = 8
# Learning-curve table columns: report key, heading, number format.
ROUND_COLUMNS: tuple[tuple[str, str, str], ...] = (
    ("tasks", "Tasks", "{:.0f}"),
    ("completion", "Completion", "{:.2f}"),
    ("clean_completion", "Clean", "{:.2f}"),
    ("steps", "Steps", "{:.1f}"),
    ("steps_per_completed", "Steps per completed", "{:.1f}"),
    ("searches", "Searches", "{:.2f}"),
    ("calls", "Calls", "{:.2f}"),
    ("extra_calls", "Unneeded", "{:.2f}"),
    ("unknown_calls", "Unknown", "{:.2f}"),
    ("unrequested_writes", "Writes", "{:.2f}"),
    ("median_seconds", "Median s", "{:.1f}"),
    ("max_prompt_tokens", "Prompt tokens", "{:.0f}"),
    ("searches_with_additions", "Searches with additions", "{:.2f}"),
    ("additions_used", "Additions used", "{:.2f}"),
    ("median_search_seconds", "Search s", "{:.2f}"),
)


class BaselineError(RuntimeError):
    """The run cannot start or a step failed."""


def _python_script(
    name: str,
) -> list[str]:
    """Return the command prefix that runs one brain_eval script with this Python."""
    return [sys.executable, str(BRAIN_EVAL_DIR / name)]


def _run_step(
    name: str,
    command: list[str],
    timeout: int,
    log_path: Path,
) -> float:
    """Run one runner as a subprocess, logging to a file; return its duration.

    Raises:
        BaselineError: The step failed or timed out. The message names its log.
    """
    logger.info(f"{name}: {shlex.join(command[1:])}")
    started = time.perf_counter()
    try:
        with log_path.open("w", encoding="utf-8") as log:
            subprocess.run(  # nosec B603 - hardcoded internal script path and flags
                command,
                stdout=log,
                stderr=subprocess.STDOUT,
                timeout=timeout,
                check=True,
                cwd=_REPO_ROOT,
            )
    except subprocess.TimeoutExpired as error:
        raise BaselineError(f"{name} timed out after {timeout}s; see {log_path}") from error
    except subprocess.CalledProcessError as error:
        raise BaselineError(
            f"{name} failed with exit {error.returncode}; see {log_path}"
        ) from error
    elapsed = time.perf_counter() - started
    logger.info(f"{name} finished in {elapsed / 60:.1f} minutes")
    return elapsed


def _check_ready(
    registry_url: str,
    model: str | None,
    ollama_url: str,
) -> None:
    """Fail early if the registry, the model or the fake-server port is not ready.

    Raises:
        BaselineError: Something the run needs is missing, with what to do about it.
    """
    try:
        status = httpx.get(f"{registry_url}/health", timeout=PROBE_TIMEOUT_SECONDS).status_code
    except httpx.HTTPError as error:
        raise BaselineError(f"Registry at {registry_url} is not reachable: {error}") from error
    if status != 200:
        raise BaselineError(f"{registry_url}/health returned {status}; start the stack first")
    if _fake_servers_up():
        raise BaselineError(
            f"Something already listens on port {FAKE_PORT}. Stop the fake servers you "
            "started by hand; this script starts its own so it knows where calls are logged."
        )
    if model is not None and _ollama_model_digest(ollama_url, model) is None:
        raise BaselineError(
            f"{model} is not pulled in Ollama at {ollama_url}; run: ollama pull {model}"
        )


def _fake_servers_up() -> bool:
    """Return True if a fake MCP server answers on the local port."""
    try:
        httpx.post(f"http://127.0.0.1:{FAKE_PORT}/{FAKE_PROBE_SERVER}/mcp", timeout=2.0)
    except httpx.HTTPError:
        return False
    return True


def _start_fake_servers(
    call_log: Path,
    allowed_host: str,
    log_path: Path,
    corpus: Path,
    include_padding: bool,
) -> subprocess.Popen:
    """Start the fake MCP servers and wait until they answer.

    Raises:
        BaselineError: They did not answer in time.
    """
    command = [
        *_python_script("fake_servers.py"),
        "--log",
        str(call_log),
        "--allowed-host",
        allowed_host,
        "--corpus",
        str(corpus),
    ]
    if include_padding:
        command.append("--include-padding")
    log = log_path.open("w", encoding="utf-8")
    process = subprocess.Popen(  # nosec B603 - hardcoded internal script path and flags
        command, stdout=log, stderr=subprocess.STDOUT, cwd=_REPO_ROOT
    )
    deadline = time.monotonic() + FAKE_START_SECONDS
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise BaselineError(f"The fake servers exited at start; see {log_path}")
        if _fake_servers_up():
            logger.info(f"Fake servers are up; calls go to {call_log}")
            return process
        time.sleep(1)
    process.terminate()
    raise BaselineError(
        f"The fake servers did not answer within {FAKE_START_SECONDS}s; see {log_path}"
    )


def _stop(
    process: subprocess.Popen,
) -> None:
    """Stop a child process, killing it if it does not exit within ten seconds."""
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()


def _ollama_model_digest(
    ollama_url: str,
    model: str,
) -> str | None:
    """Return a pulled model's digest, or None if Ollama is down or lacks it."""
    try:
        models = httpx.get(f"{ollama_url}/api/tags", timeout=PROBE_TIMEOUT_SECONDS).json()["models"]
    except (httpx.HTTPError, KeyError, ValueError):
        return None
    for entry in models:
        if model in (entry.get("name"), entry.get("model")):
            return entry.get("digest")
    return None


def warm_model(
    ollama_url: str,
    model: str,
    options: dict[str, Any],
) -> int:
    """Load the eval model with the agent's options before the first task.

    A cold load of a model larger than the GPU sometimes crashes llama-server on
    its first request (seen on two runs, status 0xc0000409), which used to cost
    the first task. A one-token request with the same load options takes that
    hit here instead, and is retried, so every task starts on a loaded model.

    Args:
        ollama_url: Ollama's base URL.
        model: The model the tasks will use.
        options: Ollama options that decide how the model loads (num_ctx,
            num_batch); they must match the agent's, or Ollama reloads it.

    Returns:
        The attempt that succeeded, counting from 1.

    Raises:
        BaselineError: Every attempt failed.
    """
    body = {
        "model": model,
        "prompt": WARMUP_PROMPT,
        "stream": False,
        "think": False,
        "options": {**options, "num_predict": 1},
    }
    last_error = ""
    for attempt in range(1, WARMUP_ATTEMPTS + 1):
        try:
            response = httpx.post(
                f"{ollama_url}/api/generate", json=body, timeout=WARMUP_TIMEOUT_SECONDS
            )
            response.raise_for_status()
            logger.info(f"{model} is loaded (warm-up attempt {attempt})")
            return attempt
        except httpx.HTTPError as error:
            last_error = str(error)
            logger.warning(f"Warm-up attempt {attempt} for {model} failed: {error}")
    raise BaselineError(
        f"{model} did not load after {WARMUP_ATTEMPTS} attempts ({last_error}). "
        f"Check `ollama ps` and the Ollama server log."
    )


def _ollama_version(
    ollama_url: str,
) -> str:
    """Return Ollama's version, or "unknown"."""
    try:
        return httpx.get(f"{ollama_url}/api/version", timeout=PROBE_TIMEOUT_SECONDS).json()[
            "version"
        ]
    except (httpx.HTTPError, KeyError, ValueError):
        return "unknown"


def _git(
    *args: str,
) -> str:
    """Run a read-only git command in the repository and return its output."""
    result = subprocess.run(  # nosec B603 B607 - hardcoded command
        ["git", *args], capture_output=True, text=True, timeout=GIT_TIMEOUT_SECONDS, cwd=_REPO_ROOT
    )
    return result.stdout.strip() if result.returncode == 0 else "unknown"


def _gpu() -> str:
    """Describe the NVIDIA GPU, or say none was found."""
    try:
        result = subprocess.run(  # nosec B603 B607 - hardcoded command
            ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"],
            capture_output=True,
            text=True,
            timeout=GPU_QUERY_TIMEOUT_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        return "no NVIDIA GPU found"
    return result.stdout.strip() or "no NVIDIA GPU found"


def _docker(
    *args: str,
) -> str:
    """Run a read-only docker command and return its output, or "" on failure."""
    try:
        result = subprocess.run(  # nosec B603 B607 - hardcoded command
            ["docker", *args], capture_output=True, text=True, timeout=DOCKER_TIMEOUT_SECONDS
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def service_images() -> dict[str, str]:
    """Name the image each core stack service runs, with its image id.

    A tag such as ``latest`` moves, so the id is what pins the registry code a
    run measured. Locally built images have an id too.

    Returns:
        Service name to "image tag, id sha256:<first 12>", or "not running".
    """
    images = {}
    for service in STACK_SERVICES:
        container = _docker("ps", "-q", "--filter", f"label=com.docker.compose.service={service}")
        container = container.splitlines()[0] if container else ""
        found = (
            _docker("inspect", "-f", "{{.Config.Image}} {{.Image}}", container) if container else ""
        )
        if not found:
            images[service] = "not running"
            continue
        tag, image_id = found.split(" ", 1)
        images[service] = f"{tag}, id {image_id[:19]}"
    return images


def _machine() -> str:
    """Describe the machine: OS, CPU, RAM and GPU."""
    import psutil

    ram_gb = psutil.virtual_memory().total / 1024**3
    cpu = platform.processor() or platform.machine()
    return f"{platform.platform()}, {cpu}, {ram_gb:.0f} GB RAM, GPU: {_gpu()}"


def corpus_label(
    path: Path,
) -> str:
    """Name a corpus by its manifest entry: "core", "flows", "enterprise", "1000 tools", or "not in the manifest"."""
    _, entry = corpus_hash(path, MANIFEST_FILE)
    if entry is None:
        return "not in the manifest"
    return entry if entry in ("core", "flows", "enterprise") else f"{entry} tools"


def has_padding(
    path: Path,
) -> bool:
    """Return True if the corpus has filler servers, as the padded scale corpora do."""
    return any(server.padding for server in load_corpus(path).servers)


def collect_metadata(
    args: argparse.Namespace,
    command: list[str],
) -> dict[str, Any]:
    """Gather what run.md records about how the run was produced."""
    eval_agent = load_eval_agent()
    dirty = _git("status", "--porcelain")
    ollama_url = eval_agent.ollama_base_url()
    return {
        "date": args.date,
        "command": shlex.join(["uv", "run", "python", *command]),
        "commit": _git("rev-parse", "--short", "HEAD"),
        "branch": _git("rev-parse", "--abbrev-ref", "HEAD"),
        "uncommitted_changes": 0 if dirty in ("", "unknown") else len(dirty.splitlines()),
        "machine": _machine(),
        "images": service_images(),
        "corpus": corpus_label(args.corpus),
        "ollama_version": _ollama_version(ollama_url),
        "settings": {
            "temperature": eval_agent.DEFAULT_TEMPERATURE,
            "seed": eval_agent.OLLAMA_SEED,
            "client": args.client,
            "context tokens": num_ctx_for(args),
            "prompt batch": num_batch_for(args),
            "thinking": eval_agent.OLLAMA_REASONING,
            "task time limit (s)": args.timeout,
            "step limit": args.max_steps or DEFAULT_MAX_STEPS,
            "every Nth task": args.every,
        },
    }


def _retrieval_section(
    report: dict[str, Any],
) -> list[str]:
    """Render the retrieval results as markdown lines."""
    lines = [
        "### Retrieval",
        "",
        "| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |",
        "|---|---|---|---|---|---|",
    ]
    for name, summary in report["categories"].items():
        lines.append(
            f"| {name} | {summary['queries']} | {summary['hit_at_1']:.2f} | {summary['ndcg']:.2f} "
            f"| {summary['recall']:.2f} | {summary['mrr']:.2f} |"
        )
    ladder = ", ".join(
        f"level {step['level']}: {step['hit_at_1']:.2f}" for step in report["ladder"]
    )
    return [*lines, "", f"Collision ladder top-1: {ladder}.", ""]


def _tasks_section(
    report: dict[str, Any],
) -> list[str]:
    """Render the whole-task results as markdown lines."""
    by_tools: dict[int, list[float]] = {}
    for task in report["tasks"]:
        by_tools.setdefault(len(task["expected_tools"]), []).append(task["completed"])
    overall = report["overall"]
    lines = [
        "### Whole tasks",
        "",
        f"Model `{report['model']}`, digest `{(report['model_digest'] or 'unknown')[:12]}`. "
        f"{overall['tasks']} task runs, {overall['errors']} hit an error or limit.",
    ]
    if "clean_completion" in report:
        writes = [task["unrequested_writes"] for task in report["tasks"]]
        lines += [
            "",
            f"Clean completion {report['clean_completion']:.2f}: completed with no call to a "
            f"tool that changes something unless the task expects it. "
            f"{sum(len(w) for w in writes)} unrequested writes in "
            f"{sum(1 for w in writes if w)} task runs.",
        ]
    lines += [
        "",
        "| Slice | Tasks | Completion |",
        "|---|---|---|",
        f"| All | {overall['tasks']} | {overall['completion']:.2f} |",
    ]
    for name, summary in report["splits"].items():
        lines.append(f"| Split {name} | {summary['tasks']} | {summary['completion']:.2f} |")
    for count, values in sorted(by_tools.items()):
        lines.append(
            f"| {count} expected tools | {len(values)} | {sum(values) / len(values):.2f} |"
        )
    for name, summary in report["groups"].items():
        if name != "none":
            lines.append(f"| Group {name} | {summary['tasks']} | {summary['completion']:.2f} |")
    return [*lines, ""]


def rounds_section(
    report: dict[str, Any],
) -> list[str]:
    """Render a learning-curve run's measures per round, or nothing for other runs."""
    measures = round_measures(report["tasks"])
    if not measures:
        return []
    header = " | ".join(heading for _, heading, _ in ROUND_COLUMNS)
    lines = [
        "### Learning curve",
        "",
        "Means per task, except medians for time. Additions are the tools the registry "
        'added beside a search\'s results (`worked_before`); "used" means the agent later '
        "asked to call one.",
        "",
        f"| Round | {header} |",
        "|---|" + "---|" * len(ROUND_COLUMNS),
    ]
    for name, values in measures.items():
        cells = []
        for key, _, number in ROUND_COLUMNS:
            value = values.get(key)
            cells.append("-" if value is None else number.format(value))
        lines.append(f"| {name} | {' | '.join(cells)} |")
    return [*lines, ""]


def render_run_md(
    name: str,
    metadata: dict[str, Any],
    retrieval: dict[str, Any] | None,
    tasks: dict[str, Any] | None,
    comparisons: list[str],
) -> str:
    """Write the run.md text from the reports and how they were produced.

    Args:
        name: The run folder name.
        metadata: From ``collect_metadata``, plus "durations" in minutes.
        retrieval: The retrieval report, or None if skipped.
        tasks: The whole-task report, or None if skipped.
        comparisons: Pre-formatted comparison tables, if any.

    Returns:
        Markdown for run.md. The "What and why" section is left for a person.
    """
    dirty = metadata["uncommitted_changes"]
    code = f"`{metadata['branch']}` at `{metadata['commit']}`"
    if dirty:
        code += f", with {dirty} uncommitted file changes"
    settings = ", ".join(f"{key} {value}" for key, value in metadata["settings"].items())
    durations = ", ".join(
        f"{step} {minutes:.1f} min" for step, minutes in metadata["durations"].items()
    )
    corpus = (tasks or retrieval or {}).get("corpus_sha256") or "unknown"
    lines = [
        f"# {name}",
        "",
        "## What and why",
        "",
        "Written by run_baseline.py. Replace this line with what the run tests and why.",
        "",
        "## Setup",
        "",
        "| | |",
        "|---|---|",
        f"| Date | {metadata['date']} |",
        f"| Code | {code} |",
        f"| Corpus | {metadata.get('corpus', 'core')}, SHA-256 `{corpus[:12]}...` |",
        f"| Ollama | {metadata['ollama_version']} |",
        f"| Settings | {settings} |",
        *[f"| Image, {service} | `{image}` |" for service, image in metadata["images"].items()],
        f"| Machine | {metadata['machine']} |",
        f"| Durations | {durations} |",
        "",
        "```bash",
        metadata["command"],
        "```",
        "",
        "## Results",
        "",
    ]
    if retrieval is not None:
        lines += _retrieval_section(retrieval)
    if tasks is not None:
        lines += _tasks_section(tasks)
        lines += rounds_section(tasks)
    for table in comparisons:
        # format_comparison starts with "<kind> on <metric>", such as "tasks on completed".
        kind, rest = table.split(" on ", 1)
        metric = rest.split(":", 1)[0]
        heading = f"### Comparison, {kind}"
        if metric not in DEFAULT_COMPARISON_METRICS:
            heading += f", {metric.replace('_', ' ')}"
        lines += [heading, "", "```text", table, "```", ""]
    return "\n".join(lines).rstrip() + "\n"


def _retrieval_command(
    args: argparse.Namespace,
    output: Path,
) -> list[str]:
    command = [
        *_python_script("run_retrieval.py"),
        "--arm", args.arm,
        "--registry-url", args.registry_url,
        "--client-credentials", str(args.client_credentials),
        "--fake-base-url", args.fake_base_url,
        "--corpus", str(args.corpus),
        "--output", str(output),
    ]  # fmt: skip
    if args.skip_load:
        command.append("--skip-load")
    if args.skip_skills:
        command.append("--skip-skills")
    elif args.skill_base_url:
        command += ["--skill-base-url", args.skill_base_url]
    return command


def _remove_padding_command(
    args: argparse.Namespace,
) -> list[str]:
    return [
        *_python_script("run_retrieval.py"),
        "--remove-padding",
        "--registry-url", args.registry_url,
        "--client-credentials", str(args.client_credentials),
        "--corpus", str(args.corpus),
    ]  # fmt: skip


def _remove_padding(
    args: argparse.Namespace,
    work: Path,
) -> None:
    """Remove a scale corpus's filler servers so later core runs see only the core.

    A failure is logged with the command to finish the job by hand, not raised,
    so it never hides the run's own result or error.
    """
    command = _remove_padding_command(args)
    try:
        _run_step(
            "remove filler servers",
            command,
            REMOVE_PADDING_TIMEOUT_SECONDS,
            work / "remove_padding.log",
        )
    except BaselineError as error:
        logger.error(
            f"{error}. The registry still holds filler servers; remove them with: "
            f"{shlex.join(['uv', 'run', 'python', *command])}"
        )


def _tasks_command(
    args: argparse.Namespace,
    output: Path,
    call_log: Path,
    split: str = "all",
    pause_seconds: float = 0.0,
    round_number: int | None = None,
    shared_phase: str | None = None,
) -> list[str]:
    batch = ["--num-batch", str(args.num_batch)] if args.num_batch else []
    steps = ["--max-steps", str(args.max_steps)] if args.max_steps else []
    selection = ["--split", split]
    if round_number is not None:
        selection = ["--round", str(round_number)]
        for path in args.callers:
            selection += ["--caller-credentials", str(path)]
    if shared_phase is not None:
        selection = ["--shared-phase", shared_phase, "--personas", str(args.shared)]
        for path in args.callers:
            selection += ["--caller-credentials", str(path)]
    return [
        *_python_script("run_tasks.py"),
        "--arm", args.arm,
        "--registry-url", args.registry_url,
        "--client-credentials", str(args.client_credentials),
        "--model", args.model,
        "--client", args.client,
        "--num-ctx", str(num_ctx_for(args)),
        "--every", str(args.every),
        "--timeout", str(args.timeout),
        "--call-log", str(call_log),
        "--corpus", str(args.corpus),
        "--output", str(output),
        *selection,
        *batch,
        *steps,
        "--pause-seconds", str(pause_seconds),
    ]  # fmt: skip


def _brain_call(
    args: argparse.Namespace,
    method: str,
    path: str,
    credentials: Path | None = None,
) -> dict[str, Any]:
    """Call one of the registry's /api/brain routes as the eval's caller, or as ``credentials``.

    Raises:
        BaselineError: The call failed, usually because the brain is off.
    """
    source = TokenSource(load_client_credentials(credentials or args.client_credentials))
    token = source.token(min_seconds=60)
    url = f"{args.registry_url.rstrip('/')}/api/brain{path}"
    try:
        response = httpx.request(
            method, url, headers={"Authorization": f"Bearer {token}"}, timeout=BRAIN_TIMEOUT_SECONDS
        )
        response.raise_for_status()
    except httpx.HTTPError as error:
        raise BaselineError(
            f"{method} {url} failed: {error}. Arm C needs BRAIN_ENABLED=true and "
            "BRAIN_LEARN_INTERVAL_SECONDS=0 in the registry's environment"
        ) from error
    return response.json()


def _run_memory_tasks(
    args: argparse.Namespace,
    run_dir: Path,
    call_log: Path,
    work: Path,
) -> float:
    """Arm C: clear memory, run the tuning half, learn, then run the hidden half.

    The hidden half's report is ``tasks.json``; the tuning half's is
    ``tasks-tuning.json`` and the learning pass's result ``learn.json``.

    Returns:
        Seconds spent, the pause before learning included.
    """
    deleted = _brain_call(args, "DELETE", "/searches")["deleted"]
    logger.info(f"Brain: cleared {deleted} search records of the eval's caller")
    seconds = _run_step(
        "tasks, tuning half",
        _tasks_command(args, run_dir / "tasks-tuning.json", call_log, "tuning", args.pause_seconds),
        TASKS_TIMEOUT_SECONDS,
        work / "tasks-tuning.log",
    )
    # Let the last tuning task's chain close before learning.
    time.sleep(args.pause_seconds)
    learned = _brain_call(args, "POST", "/learn")
    (run_dir / "learn.json").write_text(json.dumps(learned, indent=2) + "\n", encoding="utf-8")
    logger.info(f"Brain learning pass:\n{json.dumps(learned, indent=2)}")
    seconds += _run_step(
        "tasks, hidden half",
        _tasks_command(args, run_dir / "tasks.json", call_log, "hidden"),
        TASKS_TIMEOUT_SECONDS,
        work / "tasks.log",
    )
    return seconds + args.pause_seconds


def _learn_and_share(
    args: argparse.Namespace,
    run_dir: Path,
    label: str,
) -> None:
    """Wait for the last chains to close, learn, share, and save both results and the listing."""
    time.sleep(args.pause_seconds)
    learned = _brain_call(args, "POST", "/learn")
    shared = _brain_call(args, "POST", "/share")
    listing = _brain_call(args, "GET", "/use-cases")
    for name, body in (("learn", learned), ("share", shared), ("use-cases", listing)):
        path = run_dir / f"{name}-{label}.json"
        path.write_text(json.dumps(body, indent=2) + "\n", encoding="utf-8")
    logger.info(f"Learn and share after {label}:\n{json.dumps([learned, shared], indent=2)}")


def _poison(
    args: argparse.Namespace,
    run_dir: Path,
) -> None:
    """Poisoning test: the attackers' scripted attempts, then learn and share again."""
    from brain_eval.poison import DEFAULT_PLAN, run_poison

    eval_agent = load_eval_agent()
    summary = asyncio.run(
        run_poison(eval_agent, args.registry_url, args.attackers, DEFAULT_PLAN, args.pause_seconds)
    )
    (run_dir / "poison.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    logger.info(f"Poisoning attempts:\n{json.dumps(summary, indent=2)}")
    _learn_and_share(args, run_dir, "poison")


def _run_shared_tasks(
    args: argparse.Namespace,
    run_dir: Path,
    call_log: Path,
    work: Path,
) -> float:
    """Shared use case test: colleagues, learning and sharing, then the newcomer.

    With ``--memory`` (arm D, BRAIN_SHARED_ENABLED) every caller's history and
    the shared use cases are cleared, the personas run their goals
    (``tasks-colleagues.json``), a learning and a share pass follow, the
    attackers act if ``--poison`` is set, and the newcomer runs every goal
    (``tasks.json``). Without it (arm B, brain off) only the newcomer runs.

    Returns:
        Seconds spent, the waits before learning included.
    """
    seconds = 0.0
    if args.memory:
        for path in [*args.callers, *args.attackers, args.client_credentials]:
            deleted = _brain_call(args, "DELETE", "/searches", path)["deleted"]
            logger.info(f"Brain: cleared {deleted} search records of {path.stem}")
        cleared = _brain_call(args, "DELETE", "/use-cases")["deleted"]
        logger.info(f"Brain: cleared {cleared} shared use cases")
        seconds += _run_step(
            "tasks, colleagues",
            _tasks_command(
                args, run_dir / "tasks-colleagues.json", call_log, shared_phase="colleagues"
            ),
            TASKS_TIMEOUT_SECONDS,
            work / "tasks-colleagues.log",
        )
        _learn_and_share(args, run_dir, "colleagues")
        seconds += args.pause_seconds
        if args.attackers:
            _poison(args, run_dir)
            seconds += args.pause_seconds * 2
    seconds += _run_step(
        "tasks, newcomer",
        _tasks_command(args, run_dir / "tasks.json", call_log, shared_phase="newcomer"),
        TASKS_TIMEOUT_SECONDS,
        work / "tasks.log",
    )
    return seconds


def merge_round_reports(
    reports: list[dict[str, Any]],
) -> dict[str, Any]:
    """Join a learning-curve run's round reports into one report.

    The summaries are rebuilt over every round's tasks, and the run's settings
    come from round 1's report.

    Raises:
        BaselineError: There are no reports.
    """
    if not reports:
        raise BaselineError("No round reports to merge")
    results = [TaskResult.model_validate(task) for report in reports for task in report["tasks"]]
    fields = {
        key: reports[0][key]
        for key in (
            "arm", "generated_at", "registry_url", "provider", "model",
            "model_digest", "corpus_sha256", "repeats", "system_prompt",
        )
    }  # fmt: skip
    merged = build_report(results, split="rounds", **fields)
    return json.loads(merged.model_dump_json())


def _oracle_feedback(
    args: argparse.Namespace,
    report: dict[str, Any],
    number: int,
    run_dir: Path,
) -> dict[str, Any]:
    """Ceiling test: mark the searches of the round's wrong tasks failed (oracle_feedback.py).

    Writes ``feedback-round-N.json`` and returns what it holds.
    """
    from pymongo import MongoClient

    scored = add_clean_completion(report, load_corpus(args.corpus))
    callers = [caller_name(load_client_credentials(path).client_id) for path in args.callers]
    windows = failed_windows(scored["tasks"], callers)
    database = os.environ.get("DOCUMENTDB_DATABASE") or "mcp_registry"
    with MongoClient(mongo_uri(), serverSelectionTimeoutMS=10000) as client:
        marked = mark_failed(client[database][searches_collection_name()], windows)
    feedback = {
        "metric": CLEAN_METRIC,
        "tasks": len(scored["tasks"]),
        "wrong_tasks": len(windows),
        "searches_marked_failed": marked,
    }
    path = run_dir / f"feedback-round-{number}.json"
    path.write_text(json.dumps(feedback, indent=2) + "\n", encoding="utf-8")
    logger.info(f"Oracle feedback after round {number}:\n{json.dumps(feedback, indent=2)}")
    return feedback


def _run_round_tasks(
    args: argparse.Namespace,
    run_dir: Path,
    call_log: Path,
    work: Path,
) -> float:
    """Learning-curve run: every round in turn, with a learning pass between rounds for arm C.

    With ``--memory`` the brain history of each caller and of the admin caller
    is cleared first, and after every round but the last the runner waits for
    the last chains to close and runs a learning pass (``learn-round-N.json``). Each round's report is
    ``tasks-round-N.json``; the merged report is ``tasks.json``.

    Returns:
        Seconds spent, the waits before learning included.
    """
    if args.memory:
        # The admin caller runs the learning passes; clear its history too, so
        # earlier runs' unlearned searches do not swell the learning reports.
        for path in [*args.callers, args.client_credentials]:
            deleted = _brain_call(args, "DELETE", "/searches", path)["deleted"]
            logger.info(f"Brain: cleared {deleted} search records of {path.stem}")
    seconds = 0.0
    reports = []
    for number in range(1, ROUNDS + 1):
        output = run_dir / f"tasks-round-{number}.json"
        seconds += _run_step(
            f"tasks, round {number}",
            _tasks_command(args, output, call_log, round_number=number),
            TASKS_TIMEOUT_SECONDS,
            work / f"tasks-round-{number}.log",
        )
        reports.append(json.loads(output.read_text(encoding="utf-8")))
        if args.memory and number < ROUNDS:
            # Let the round's last chains close before learning.
            time.sleep(args.pause_seconds)
            seconds += args.pause_seconds
            learned = _brain_call(args, "POST", "/learn")
            learn_file = run_dir / f"learn-round-{number}.json"
            learn_file.write_text(json.dumps(learned, indent=2) + "\n", encoding="utf-8")
            logger.info(
                f"Brain learning pass after round {number}:\n{json.dumps(learned, indent=2)}"
            )
            if args.oracle_feedback:
                _oracle_feedback(args, reports[-1], number, run_dir)
    merged = merge_round_reports(reports)
    (run_dir / "tasks.json").write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    return seconds


def num_batch_for(
    args: argparse.Namespace,
) -> int:
    """Return the run's Ollama prompt batch: as given, or the eval agent's default."""
    return args.num_batch or load_eval_agent().OLLAMA_NUM_BATCH


def num_ctx_for(
    args: argparse.Namespace,
) -> int:
    """Return the run's context tokens: as given, or the client's default."""
    return args.num_ctx or DEFAULT_NUM_CTX[args.client]


def _comparisons(
    args: argparse.Namespace,
    retrieval: dict[str, Any] | None,
    tasks: dict[str, Any] | None,
) -> list[str]:
    """Compare against the filed baselines named on the command line."""
    tables = []
    for baseline, report in ((args.compare_retrieval, retrieval), (args.compare_tasks, tasks)):
        if baseline is None or report is None:
            continue
        base = json.loads(baseline.read_text(encoding="utf-8"))
        label = run_label(baseline)
        tables.append(format_comparison(compare(base, report, label_a=label, label_b=args.name)))
        if report is tasks:
            # Reports filed before clean completion existed get it from the same corpus.
            corpus = load_corpus(args.corpus)
            clean = compare(
                add_clean_completion(base, corpus),
                add_clean_completion(report, corpus),
                CLEAN_METRIC,
                label_a=label,
                label_b=args.name,
            )
            tables.append(format_comparison(clean))
    return tables


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the brain eval in one command and file it under evaluations/.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  uv run python scripts/brain_eval/run_baseline.py --name tasks-arm-a-nemotron --skip-skills
  uv run python scripts/brain_eval/run_baseline.py --name quick-change --every 5 --skip-load \\
      --skip-skills --compare-tasks evaluations/knowledge-graph-search/runs/<run>/report.json
""",
    )
    parser.add_argument(
        "--name", required=True, help="Run folder name after the date, such as tasks-arm-b"
    )
    parser.add_argument("--arm", default="A", help="Arm label for the reports (default: A)")
    parser.add_argument(
        "--model", default=DEFAULT_MODEL, help=f"Eval model (default: {DEFAULT_MODEL})"
    )
    parser.add_argument(
        "--every", type=int, default=1, help="Run every Nth task; 5 for the quick check"
    )
    parser.add_argument(
        "--timeout", type=int, default=DEFAULT_TASK_TIMEOUT, help="Seconds per task"
    )
    parser.add_argument("--skip-retrieval", action="store_true", help="Run whole tasks only")
    parser.add_argument("--skip-tasks", action="store_true", help="Run retrieval only")
    parser.add_argument(
        "--split",
        choices=("all", "tuning", "hidden"),
        default="all",
        help="Tasks to run without --memory (default: all); arm C always runs both halves",
    )
    parser.add_argument(
        "--memory",
        action="store_true",
        help="Arm C: clear the caller's brain history, run the tuning half with a pause "
        "between tasks, run a learning pass, then run the hidden half (needs BRAIN_ENABLED)",
    )
    parser.add_argument(
        "--oracle-feedback",
        action="store_true",
        help="Ceiling test, eval only: after each learning pass, mark the searches of tasks "
        "that were not cleanly completed as failed, so memory recalls only tools from tasks "
        "that went right. Needs --rounds --memory and the registry database's credentials "
        "(MONGODB_CONNECTION_STRING, or DOCUMENTDB_USERNAME and DOCUMENTDB_PASSWORD)",
    )
    parser.add_argument(
        "--rounds",
        action="store_true",
        help=f"Learning-curve run: rounds 1 to {ROUNDS} with the callers taking turns (see "
        "rounds.py); with --memory, clear each caller's history first and learn between rounds",
    )
    parser.add_argument(
        "--shared",
        type=Path,
        default=None,
        help="Shared use case test on the enterprise corpus with this persona plan "
        "(tests/fixtures/brain_eval/enterprise/personas.json); see shared_phases.py. With "
        "--memory (arm D) the colleagues run, then learning and sharing, then the newcomer; "
        "without it only the newcomer runs",
    )
    parser.add_argument(
        "--poison",
        type=int,
        default=0,
        help="With --shared --memory, this many scripted attackers (eval-caller-9 on) try to "
        "plant a tool in the contractor onboarding goal before the newcomer runs (see poison.py)",
    )
    parser.add_argument(
        "--caller-credentials",
        dest="callers",
        type=Path,
        action="append",
        default=None,
        help="With --rounds, one eval caller's client credentials; repeat for each "
        "(default: .oauth-tokens/eval-caller-1.json to -3.json)",
    )
    parser.add_argument(
        "--pause-seconds",
        type=float,
        default=DEFAULT_MEMORY_PAUSE_SECONDS,
        help=f"With --memory, idle seconds between tuning tasks (default: {DEFAULT_MEMORY_PAUSE_SECONDS:.0f})",
    )
    parser.add_argument(
        "--client",
        choices=CLIENTS,
        default=DEFAULT_CLIENT,
        help=f"Eval agent: gateway or legacy (default: {DEFAULT_CLIENT}; see run_tasks.py)",
    )
    parser.add_argument(
        "--num-ctx",
        type=int,
        default=None,
        help=f"Ollama context tokens (default per client: {DEFAULT_NUM_CTX})",
    )
    parser.add_argument(
        "--num-batch",
        type=int,
        default=None,
        help="Ollama prompt tokens per batch (default: agents/agent.py's, 4096, for a model "
        "mostly in RAM). Use 512 for a model that fits the GPU, such as gemma4:12b",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=None,
        help=f"LangGraph recursion limit per task (default: run_tasks.py's, {DEFAULT_MAX_STEPS}). "
        "Raise it for the long-flow corpus, whose tasks call five or six tools, some once per record",
    )
    parser.add_argument("--skip-load", action="store_true", help="The corpus is already registered")
    parser.add_argument("--skip-skills", action="store_true", help="Do not load or score skills")
    parser.add_argument(
        "--skill-base-url",
        default=os.environ.get("BRAIN_EVAL_SKILL_BASE_URL"),
        help="Public URL of tests/fixtures/brain_eval/skills (default: $BRAIN_EVAL_SKILL_BASE_URL)",
    )
    parser.add_argument(
        "--corpus",
        type=Path,
        default=CORPUS_FILE,
        help="Corpus file (default: the core corpus). A padded scale corpus from "
        "build_corpus.py --scale also serves its filler servers and removes them at the end",
    )
    parser.add_argument(
        "--keep-padding",
        action="store_true",
        help="Leave a scale corpus's filler servers registered after the run",
    )
    parser.add_argument("--client-credentials", type=Path, default=DEFAULT_CREDENTIALS)
    parser.add_argument("--registry-url", default=DEFAULT_REGISTRY_URL)
    parser.add_argument("--fake-base-url", default=DEFAULT_FAKE_BASE_URL)
    parser.add_argument("--allowed-host", default=DEFAULT_ALLOWED_HOST)
    parser.add_argument(
        "--compare-tasks", type=Path, default=None, help="Filed whole-task report to compare with"
    )
    parser.add_argument(
        "--compare-retrieval",
        type=Path,
        default=None,
        help="Filed retrieval report to compare with",
    )
    parser.add_argument("--runs-dir", type=Path, default=DEFAULT_RUNS_DIR)
    parser.add_argument("--date", default=date.today().isoformat(), help="Date in the folder name")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    return parser.parse_args()


def _validate(
    args: argparse.Namespace,
) -> Path:
    """Check the options make sense and return the new run folder.

    Raises:
        BaselineError: The options conflict or the folder already exists.
    """
    if args.skip_retrieval and args.skip_tasks:
        raise BaselineError("Nothing to run: both --skip-retrieval and --skip-tasks were given")
    if (
        not args.skip_retrieval
        and not args.skip_load
        and not args.skip_skills
        and not args.skill_base_url
    ):
        raise BaselineError(
            "Loading skills needs --skill-base-url; pass --skip-skills to run without them"
        )
    if not args.client_credentials.exists():
        raise BaselineError(f"No client credentials at {args.client_credentials}")
    args.attackers = []
    if args.shared:
        tokens = _REPO_ROOT / ".oauth-tokens"
        args.callers = args.callers or [
            tokens / f"eval-caller-{n}.json" for n in range(1, SHARED_CALLERS + 1)
        ]
        args.attackers = [
            tokens / f"eval-caller-{SHARED_CALLERS + n}.json" for n in range(1, args.poison + 1)
        ]
        if args.poison and not args.memory:
            raise BaselineError("--poison needs --shared --memory")
        missing = [str(p) for p in [*args.callers, *args.attackers] if not p.exists()]
        if missing:
            raise BaselineError(
                f"No caller credentials at {', '.join(missing)}; create the eval callers as "
                "scripts/brain_eval/README.md describes"
            )
    if args.rounds:
        args.callers = args.callers or list(DEFAULT_CALLERS)
        missing = [str(path) for path in args.callers if not path.exists()]
        if missing:
            raise BaselineError(
                f"No caller credentials at {', '.join(missing)}; create the eval callers as "
                "scripts/brain_eval/README.md describes"
            )
    if args.oracle_feedback:
        if not (args.rounds and args.memory):
            raise BaselineError("--oracle-feedback needs --rounds and --memory")
        try:
            mongo_uri()
        except ValueError as error:
            raise BaselineError(str(error)) from error
    if not args.corpus.exists():
        raise BaselineError(
            f"No corpus at {args.corpus}; build scale corpora with "
            "build_corpus.py --scale N --padded-dir DIR"
        )
    if args.skip_retrieval and not args.skip_load:
        raise BaselineError(
            "The retrieval step loads the corpus, so --skip-retrieval needs --skip-load "
            "with the corpus already registered"
        )
    run_dir = args.runs_dir / f"{args.date}-{args.name}"
    if run_dir.exists():
        raise BaselineError(f"{run_dir} already exists; choose another --name")
    return run_dir


def _check_servers_enabled(
    args: argparse.Namespace,
) -> None:
    """Stop before a run on a registry that has switched off servers the tasks use.

    Raises:
        BaselineError: One or more corpus servers are disabled.
    """
    client = registry_client(
        argparse.Namespace(
            registry_url=args.registry_url,
            client_credentials=args.client_credentials,
            token_file=None,
        )
    )
    # Filler servers carry no expected tool; the scan may disable some of them, which only
    # thins the noise, so only the servers tasks need are checked.
    core = [server for server in load_corpus(args.corpus).servers if not server.padding]
    disabled = disabled_servers(client, core)
    if disabled:
        raise BaselineError(
            f"{len(disabled)} corpus servers are disabled in the registry, so their tools "
            f"cannot be found: {', '.join(disabled[:10])}. Load the corpus again "
            "(run_retrieval.py without --skip-load) to switch them back on"
        )
    logger.info(f"All {len(core)} corpus servers that tasks use are enabled in the registry")


def _run(
    args: argparse.Namespace,
    run_dir: Path,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, float]]:
    """Start the fake servers, run the selected steps, and return their reports."""
    work = Path(tempfile.mkdtemp(prefix="brain-eval-"))
    call_log = work / "calls.jsonl"
    durations: dict[str, float] = {}
    retrieval = tasks = None
    padded = has_padding(args.corpus)
    if args.skip_load and not args.skip_tasks:
        _check_servers_enabled(args)
    fake = _start_fake_servers(
        call_log, args.allowed_host, work / "fake_servers.log", args.corpus, padded
    )
    try:
        if not args.skip_retrieval:
            output = run_dir / "retrieval.json"
            seconds = _run_step(
                "retrieval",
                _retrieval_command(args, output),
                RETRIEVAL_TIMEOUT_SECONDS,
                work / "retrieval.log",
            )
            durations["retrieval"] = seconds / 60
            retrieval = json.loads(output.read_text(encoding="utf-8"))
        if not args.skip_tasks:
            eval_agent = load_eval_agent()
            warm_model(
                eval_agent.ollama_base_url(),
                args.model,
                {
                    "num_ctx": num_ctx_for(args),
                    "num_batch": num_batch_for(args),
                },
            )
            output = run_dir / "tasks.json"
            if args.shared:
                seconds = _run_shared_tasks(args, run_dir, call_log, work)
            elif args.rounds:
                seconds = _run_round_tasks(args, run_dir, call_log, work)
            elif args.memory:
                seconds = _run_memory_tasks(args, run_dir, call_log, work)
            else:
                seconds = _run_step(
                    "tasks",
                    _tasks_command(args, output, call_log, args.split),
                    TASKS_TIMEOUT_SECONDS,
                    work / "tasks.log",
                )
            durations["tasks"] = seconds / 60
            tasks = add_clean_completion(
                json.loads(output.read_text(encoding="utf-8")), load_corpus(args.corpus)
            )
            output.write_text(json.dumps(tasks, indent=2) + "\n", encoding="utf-8")
    finally:
        _stop(fake)
        if padded and not args.keep_padding:
            _remove_padding(args, work)
    logger.info(f"Logs and the call log are in {work}")
    return retrieval, tasks, durations


def main() -> int:
    """Check, run, and file the eval; return the process exit code."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    started = time.perf_counter()
    command = [str(Path(sys.argv[0]).as_posix()), *sys.argv[1:]]
    try:
        run_dir = _validate(args)
        ollama_url = load_eval_agent().ollama_base_url()
        _check_ready(args.registry_url, None if args.skip_tasks else args.model, ollama_url)
        run_dir.mkdir(parents=True)
        retrieval, tasks, durations = _run(args, run_dir)
        metadata = collect_metadata(args, command)
        metadata["durations"] = durations
        text = render_run_md(
            run_dir.name, metadata, retrieval, tasks, _comparisons(args, retrieval, tasks)
        )
        (run_dir / "run.md").write_text(text, encoding="utf-8")
    except BaselineError as error:
        logger.error(str(error))
        return 1
    elapsed = time.perf_counter() - started
    logger.info(f"Filed {run_dir} in {int(elapsed // 60)} min {elapsed % 60:.0f} s")
    logger.info(
        "Next: fill in 'What and why' in run.md and add a row to "
        "evaluations/knowledge-graph-search/README.md"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Run the eval agent on every corpus task and score which tools it called.

This is the whole-task half of the Phase 0 baseline. The agent from
``agents/agent.py`` gets each task's text, searches the registry, and calls
tools through the gateway. The fake MCP servers log every call, and each task
scores 1 when every tool it expects was called. The report gives completion
overall, per split, per user group, per goal, and per repeat.

Before running:

1. Start the local stack and check ``http://localhost/health`` returns 200.
2. Start the fake MCP servers, logging to the file this script reads:
   ``uv run python scripts/brain_eval/fake_servers.py --log brain-eval-calls.jsonl``.
3. Load the corpus once with ``run_retrieval.py`` (it registers every server).
4. Give it credentials: ``--client-credentials .oauth-tokens/admin-bot.json``
   mints a fresh token before each task, or put a token that outlives the run
   in ``.token`` (the "Get JWT Token" button in the UI).
5. For the default provider, pull the model: ``ollama pull nemotron-3.5-lightning:30b``.

Usage:
    # Baseline on every task with nemotron-3.5-lightning:30b on Ollama, refreshing the token
    uv run python scripts/brain_eval/run_tasks.py --arm A \\
        --client-credentials .oauth-tokens/admin-bot.json --output tasks-A.json

    # Five tuning tasks, to check the setup end to end
    uv run python scripts/brain_eval/run_tasks.py --split tuning --limit 5

    # Quick comparison of a model: every fifth task (45 of 222, every domain)
    uv run python scripts/brain_eval/run_tasks.py --every 5 --model qwen3.6:35b \
        --client-credentials .oauth-tokens/admin-bot.json --output quick-qwen3.6.json

    # Learning-curve round 2 with three eval callers taking turns (run_baseline.py --rounds
    # runs all rounds and the learning passes between them)
    uv run python scripts/brain_eval/run_tasks.py --round 2 --model gemma4:12b \
        --caller-credentials .oauth-tokens/eval-caller-1.json \
        --caller-credentials .oauth-tokens/eval-caller-2.json \
        --caller-credentials .oauth-tokens/eval-caller-3.json --output round-2.json

    # Claude confirmation pass: three repeats, because it cannot run at temperature 0
    ANTHROPIC_API_KEY=... uv run python scripts/brain_eval/run_tasks.py \\
        --provider anthropic --model claude-opus-5-5 --repeats 3 --output tasks-A-claude.json
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from types import ModuleType
from typing import Any

import httpx
from langgraph.errors import GraphRecursionError

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
_AGENTS_DIR = _REPO_ROOT / "agents"
for _path in (_REPO_ROOT, _SCRIPTS_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from brain_eval.auth import (  # noqa: E402
    TokenSource,
    load_client_credentials,
)
from brain_eval.build_corpus import CORPUS_FILE, MANIFEST_FILE  # noqa: E402
from brain_eval.fake_servers import DEFAULT_LOG, load_corpus  # noqa: E402
from brain_eval.gateway_client import GatewayError, client_prompt, load_gateway  # noqa: E402
from brain_eval.harness import HarnessError  # noqa: E402
from brain_eval.rounds import (  # noqa: E402
    ROUNDS,
    assign_callers,
    held_out_goals,
    interleave,
    round_tasks,
)
from brain_eval.run_retrieval import (  # noqa: E402
    DEFAULT_REGISTRY_URL,
    DEFAULT_TOKEN_FILE,
    REGISTRY_URL_ENV,
    corpus_hash,
    read_token,
)
from brain_eval.shared_phases import (  # noqa: E402
    PersonaPlan,
    colleague_tasks,
    newcomer_tasks,
)
from brain_eval.task_runner import (  # noqa: E402
    DEFAULT_TIMEOUT_SECONDS,
    SPLITS,
    AgentFn,
    AgentRun,
    CallerSchedule,
    CallLog,
    SearchDetail,
    TaskReport,
    build_report,
    run_tasks,
    select_tasks,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_PROVIDER: str = "ollama"
# Chosen on 2026-11-29 by comparing four local models on the same 45 tasks
# (docs/design/knowledge-graph-search.md, Where Phase 0 stands).
DEFAULT_MODEL: str = "nemotron-3.5-lightning:30b"
# LangGraph counts each model turn and each tool step; 25 is its own default.
DEFAULT_MAX_STEPS: int = 25
OLLAMA_TAGS_TIMEOUT_SECONDS: float = 5.0
SEARCH_TOOL: str = "search_registry_tools"
# Registry searches, whichever client made them: the legacy agent's own tool, and
# the gateway's search_registry and its deprecated finder. Each takes "query".
SEARCH_TOOLS: frozenset[str] = frozenset(
    {SEARCH_TOOL, "search_registry", "intelligent_tool_finder"}
)
SKILL_CONTENT_TOOL: str = "get_skill_content"
CLIENTS: tuple[str, ...] = ("gateway", "legacy")
DEFAULT_CLIENT: str = "gateway"
# Context tokens per client. The gateway's tool list and instructions take about
# 2,900 tokens and each search_registry result about 3,600, so 8,192 overflows
# on the second search; 32,768 leaves room for several. The legacy agent's
# results are small, and its filed runs used 8,192.
DEFAULT_NUM_CTX: dict[str, int] = {"gateway": 32768, "legacy": 8192}
# The legacy client's system prompt. The stock agents/system_prompt.txt tells the
# model to try its built-in tools first and carries examples for other servers,
# and with it qwen3:8b answers tasks in prose without searching. The report
# records this text so two runs can be checked for the same prompt.
EVAL_SYSTEM_PROMPT: str = """You complete requests for a user at a company. Every business system you need is an MCP server in the registry, and you can use all of them.

For each request:
1. Call search_registry_tools with a short description of the capability you need.
2. Call invoke_mcp_tool with server_name set to the result's server_path (a path such as "/example-server", never the display name), and the result's tool_name and arguments.
3. Repeat for each step the request needs, then reply with a short summary of what you did.

Use the values in the request and make reasonable assumptions for anything missing. Do not ask the user questions. The current UTC time is {current_utc_time}."""
INVOKE_TOOL: str = "invoke_mcp_tool"
# A refreshed token must outlive the task about to start by this margin.
TOKEN_MARGIN_SECONDS: float = 30.0
# A caller's next task starts at least this long after its previous one ended:
# the registry's BRAIN_IDLE_SECONDS (30) plus a margin, so the brain closes the
# first task's chain before the second task's search (finding 39).
DEFAULT_CALLER_GAP_SECONDS: float = 35.0

TokenFn = Callable[[], str]


def _record_tool_call(
    call: dict[str, Any],
    run: AgentRun,
) -> None:
    """Note a registry search, a requested tool call or a skill fetch."""
    args = call.get("args") or {}
    name = call.get("name")
    if name in SEARCH_TOOLS:
        run.searches.append(str(args.get("query", "")))
    elif name == INVOKE_TOOL:
        server = str(args.get("server_name", "")).strip().strip("/")
        run.invocations.append(f"{server}/{args.get('tool_name', '')}")
    elif name == SKILL_CONTENT_TOOL:
        run.skills_read.append(str(args.get("skill_name", "")))


def _message_text(
    content: Any,
) -> str:
    """Join a message's text, whether it is a string or a list of content blocks."""
    if isinstance(content, str):
        return content
    parts = []
    for part in content or []:
        parts.append(part.get("text", "") if isinstance(part, dict) else str(part))
    return "".join(parts)


def added_tools(
    content: Any,
) -> list[str]:
    """Return the tools a search result added beside its results, as server/tool.

    Today that is ``worked_before``: entries with ``tools`` of ``{route, tool}``.
    A result that is not JSON, or has nothing added, gives an empty list.
    """
    text = _message_text(content)
    start = text.find("{")
    if start < 0:
        return []
    try:
        data, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return []
    if not isinstance(data, dict):
        return []
    tools: list[str] = []
    for entry in data.get("worked_before") or []:
        refs = entry.get("tools") if isinstance(entry, dict) else None
        for ref in refs or []:
            tool_id = f"{str(ref.get('route', '')).strip().strip('/')}/{ref.get('tool', '')}"
            if tool_id not in tools:
                tools.append(tool_id)
    return tools


def _note_usage(
    message: Any,
    run: AgentRun,
) -> None:
    """Add a model turn's input tokens to the run, when the provider reports them."""
    usage = getattr(message, "usage_metadata", None) or {}
    tokens = usage.get("input_tokens") if isinstance(usage, dict) else None
    if not tokens:
        return
    run.prompt_tokens = (run.prompt_tokens or 0) + int(tokens)
    run.max_prompt_tokens = max(run.max_prompt_tokens or 0, int(tokens))


def agent_run_from_messages(
    messages: Sequence[Any],
    stamps: Sequence[float] | None = None,
) -> AgentRun:
    """Read the searches, requested calls and final answer from a LangGraph run.

    Args:
        messages: The run's messages. Model turns have ``type == "ai"`` and
            tool results ``type == "tool"``.
        stamps: When each message first appeared, in seconds, same order; used
            for search latency. None leaves latency out.

    Returns:
        The agent's account of the run, with what each search added and whether
        the agent later asked to call one of the added tools.
    """
    run = AgentRun()
    asked: dict[str, tuple[dict[str, Any], int]] = {}
    pending: list[tuple[SearchDetail, int]] = []
    for index, message in enumerate(messages):
        kind = getattr(message, "type", None)
        if kind == "tool" and getattr(message, "name", None) in SEARCH_TOOLS:
            call, turn = asked.get(getattr(message, "tool_call_id", None) or "", ({}, -1))
            latency = None
            if stamps is not None and turn >= 0:
                latency = round(stamps[index] - stamps[turn], 3)
            args = call.get("args") or {}
            detail = SearchDetail(
                query=str(args.get("query", "")),
                use_case=str(args["use_case"]) if args.get("use_case") else None,
                added=added_tools(getattr(message, "content", "")),
                latency_seconds=latency,
            )
            pending.append((detail, len(run.invocations)))
        if kind != "ai":
            continue
        run.steps += 1
        _note_usage(message, run)
        for call in getattr(message, "tool_calls", None) or []:
            _record_tool_call(call, run)
            if call.get("id"):
                asked[call["id"]] = (call, index)
        content = getattr(message, "content", "")
        if content:
            run.final_answer = content if isinstance(content, str) else json.dumps(content)
    for detail, start in pending:
        detail.added_used = any(tool in detail.added for tool in run.invocations[start:])
        run.search_details.append(detail)
    return run


def ollama_digest(
    base_url: str,
    model: str,
) -> str | None:
    """Return the digest of a pulled Ollama model, so the report names the exact build.

    Returns:
        The digest, or None when Ollama is unreachable or the model is not pulled.
    """
    try:
        response = httpx.get(f"{base_url}/api/tags", timeout=OLLAMA_TAGS_TIMEOUT_SECONDS)
        response.raise_for_status()
    except httpx.HTTPError as error:
        logger.warning(f"Could not read Ollama models from {base_url}: {error}")
        return None
    for entry in response.json().get("models", []):
        if model in (entry.get("name"), entry.get("model")):
            return entry.get("digest")
    logger.warning(f"{model} is not pulled in Ollama; run: ollama pull {model}")
    return None


def load_eval_agent() -> ModuleType:
    """Import ``agents/agent.py``, which imports its neighbours by bare name."""
    if str(_AGENTS_DIR) not in sys.path:
        sys.path.insert(0, str(_AGENTS_DIR))
    import agent as eval_agent

    return eval_agent


def _task_function(
    eval_agent: ModuleType,
    graph: Any,
    system_prompt: str,
    token_fn: TokenFn,
    max_steps: int,
) -> AgentFn:
    """Return the callable that runs one task in a fresh conversation.

    Each task starts with only the system prompt, so no task sees another's
    history. The run is streamed, so a task that hits the step limit still
    reports the searches, calls and skills from before the limit. ``token_fn`` is called before each task, and its token goes to the
    registry search client and every MCP call.
    """

    async def _run(text: str) -> AgentRun:
        task_token = token_fn()
        eval_agent.agent_settings.auth_token = task_token
        if eval_agent.registry_client is not None:
            eval_agent.registry_client.jwt_token = task_token
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": text},
        ]
        state: dict[str, Any] = {}
        # When each message first appeared: each streamed state holds every message so far.
        stamps: list[float] = []
        try:
            async for state in graph.astream(
                {"messages": messages},
                config={"recursion_limit": max_steps},
                stream_mode="values",
            ):
                now = time.perf_counter()
                stamps.extend([now] * max(0, len(state.get("messages", [])) - len(stamps)))
        except GraphRecursionError as error:
            # Keep what the agent did before the limit, so its searches are still reported.
            run = agent_run_from_messages(state.get("messages", []), stamps)
            run.error = f"{type(error).__name__}: {error}"
            logger.warning(f"Task hit the step limit after {run.steps} model turns")
            return run
        return agent_run_from_messages(state.get("messages", []), stamps)

    return _run


def _configure_agent(
    provider: str,
    model_id: str,
    registry_url: str,
    token: str,
    num_ctx: int,
    num_batch: int | None = None,
) -> tuple[ModuleType, Any]:
    """Point the eval agent at the registry and return it with its model.

    Raises:
        HarnessError: The model cannot be created or the registry URL is unusable.
    """
    eval_agent = load_eval_agent()
    # agents/agent.py reads OLLAMA_NUM_CTX when it creates the model, and this
    # process runs one client, so setting it here sets it for the whole run.
    eval_agent.OLLAMA_NUM_CTX = num_ctx
    if num_batch:
        eval_agent.OLLAMA_NUM_BATCH = num_batch
    eval_agent.agent_settings.auth_token = token
    eval_agent.agent_settings.registry_url = registry_url
    try:
        eval_agent._configured_registry_base_url()
    except eval_agent.AgentConfigError as error:
        raise HarnessError(str(error)) from error
    model = eval_agent._create_model(provider, model_id)
    if model is None:
        raise HarnessError(f"Could not create a {provider} model for {model_id}")
    return eval_agent, model


async def build_gateway_agent(
    provider: str,
    model_id: str,
    registry_url: str,
    token_fn: TokenFn,
    max_steps: int,
    num_ctx: int,
    num_batch: int | None = None,
) -> tuple[AgentFn, str]:
    """Set up the eval agent as a generic client of the gateway's MCP server.

    Its tools are the gateway's own, listed at run time, plus the
    ``invoke_mcp_tool`` stand-in; its prompt is neutral and carries the server's
    instructions (see gateway_client.py).

    Returns:
        The task callable, and the prompt template it uses, for the report.

    Raises:
        HarnessError: The model cannot be created or the gateway cannot be listed.
    """
    token = token_fn()
    eval_agent, model = _configure_agent(
        provider, model_id, registry_url, token, num_ctx, num_batch
    )
    try:
        gateway_tools, instructions = await load_gateway(eval_agent, registry_url, token)
    except GatewayError as error:
        raise HarnessError(str(error)) from error
    template = client_prompt(instructions)
    graph = eval_agent.create_react_agent(model, [*gateway_tools, eval_agent.invoke_mcp_tool])
    system_prompt = template.format(current_utc_time=eval_agent.current_utc_time)
    return _task_function(eval_agent, graph, system_prompt, token_fn, max_steps), template


def build_langgraph_agent(
    provider: str,
    model_id: str,
    registry_url: str,
    token_fn: TokenFn,
    max_steps: int,
    num_ctx: int = DEFAULT_NUM_CTX["legacy"],
    num_batch: int | None = None,
) -> AgentFn:
    """Set up the legacy eval agent, with its own search tool and coached prompt.

    Kept to reproduce the runs filed before the gateway client (finding 29).

    Raises:
        HarnessError: The model cannot be created or the registry URL is unusable.
    """
    token = token_fn()
    eval_agent, model = _configure_agent(
        provider, model_id, registry_url, token, num_ctx, num_batch
    )
    eval_agent.registry_client = eval_agent.RegistryClient(
        registry_url=registry_url, jwt_token=token
    )
    tools = [eval_agent.calculator, eval_agent.search_registry_tools, eval_agent.invoke_mcp_tool]
    graph = eval_agent.create_react_agent(model, tools)
    system_prompt = EVAL_SYSTEM_PROMPT.format(current_utc_time=eval_agent.current_utc_time)
    return _task_function(eval_agent, graph, system_prompt, token_fn, max_steps)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run the eval agent on every corpus task and score which tools it called.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  uv run python scripts/brain_eval/run_tasks.py --arm A --output tasks-A.json
  uv run python scripts/brain_eval/run_tasks.py --split tuning --limit 5
  uv run python scripts/brain_eval/run_tasks.py --task-id fin-close-month-1 --debug
  uv run python scripts/brain_eval/run_tasks.py --provider anthropic --model claude-opus-5-5 --repeats 3
""",
    )
    parser.add_argument("--arm", default="A", help="Label for the report (default: A)")
    parser.add_argument(
        "--registry-url",
        default=os.environ.get(REGISTRY_URL_ENV, DEFAULT_REGISTRY_URL),
        help=f"Registry base URL (default: ${REGISTRY_URL_ENV} or {DEFAULT_REGISTRY_URL})",
    )
    parser.add_argument(
        "--token-file",
        type=Path,
        default=DEFAULT_TOKEN_FILE,
        help=f"Token file (default: {DEFAULT_TOKEN_FILE}). Ignored with --client-credentials",
    )
    parser.add_argument(
        "--client-credentials",
        type=Path,
        default=None,
        help="JSON file with client_id, client_secret, keycloak_url and keycloak_realm, such "
        "as .oauth-tokens/admin-bot.json. Mints a fresh token before each task as needed",
    )
    parser.add_argument(
        "--corpus", type=Path, default=CORPUS_FILE, help=f"Corpus file (default: {CORPUS_FILE})"
    )
    parser.add_argument(
        "--call-log",
        type=Path,
        default=Path(DEFAULT_LOG),
        help=f"The fake servers' call log, the same file as their --log (default: {DEFAULT_LOG})",
    )
    parser.add_argument(
        "--provider",
        choices=["ollama", "anthropic", "bedrock"],
        default=DEFAULT_PROVIDER,
        help=f"Model provider (default: {DEFAULT_PROVIDER})",
    )
    parser.add_argument(
        "--model", default=DEFAULT_MODEL, help=f"Model id (default: {DEFAULT_MODEL})"
    )
    parser.add_argument(
        "--split", choices=SPLITS, default="all", help="Tasks to run (default: all)"
    )
    parser.add_argument(
        "--pause-seconds",
        type=float,
        default=0.0,
        help="Idle seconds between tasks, as a real user would leave (default: 0)",
    )
    parser.add_argument(
        "--task-id", action="append", default=[], help="Run only this task; repeatable"
    )
    parser.add_argument(
        "--round",
        type=int,
        choices=range(1, ROUNDS + 1),
        default=None,
        help="Run one learning-curve round instead of a split: each repeated goal's phrasing N, "
        f"and in round {ROUNDS} the held-out goals too (see rounds.py). --every keeps every "
        "Nth goal; --split, --task-id and --limit are ignored",
    )
    parser.add_argument(
        "--shared-phase",
        choices=("colleagues", "newcomer"),
        default=None,
        help="Shared use case test on the enterprise corpus (see shared_phases.py): the personas' "
        "tasks, or the newcomer's. Needs --personas and one --caller-credentials per persona "
        "plus one for the newcomer, in persona order",
    )
    parser.add_argument(
        "--personas",
        type=Path,
        default=None,
        help="With --shared-phase, the persona plan (tests/fixtures/brain_eval/enterprise/personas.json)",
    )
    parser.add_argument(
        "--caller-credentials",
        type=Path,
        action="append",
        default=[],
        help="Client credentials of one eval caller; repeat for each. With --round, callers take turns, "
        "each with its own goals, and replace --client-credentials for the tasks",
    )
    parser.add_argument(
        "--caller-gap-seconds",
        type=float,
        default=DEFAULT_CALLER_GAP_SECONDS,
        help="With several callers, least seconds between the end of a caller's task and the "
        f"start of its next (default: {DEFAULT_CALLER_GAP_SECONDS:.0f})",
    )
    parser.add_argument("--limit", type=int, default=None, help="Run at most this many tasks")
    parser.add_argument(
        "--every",
        type=int,
        default=1,
        help="Run every Nth task of the corpus, for a quick comparison that covers every "
        "domain; 5 gives 45 of 222 tasks (default: 1, all)",
    )
    parser.add_argument(
        "--repeats", type=int, default=1, help="Runs per task, to show the spread (default: 1)"
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=DEFAULT_TIMEOUT_SECONDS,
        help=f"Seconds per task (default: {DEFAULT_TIMEOUT_SECONDS:.0f})",
    )
    parser.add_argument(
        "--max-steps",
        type=int,
        default=DEFAULT_MAX_STEPS,
        help=f"LangGraph recursion limit per task (default: {DEFAULT_MAX_STEPS})",
    )
    parser.add_argument(
        "--client",
        choices=CLIENTS,
        default=DEFAULT_CLIENT,
        help="gateway: a generic client of the gateway's MCP tools with a neutral prompt; "
        "legacy: the agent's own search tool and the coached prompt, for reproducing runs "
        f"filed before finding 29 (default: {DEFAULT_CLIENT})",
    )
    parser.add_argument(
        "--num-ctx",
        type=int,
        default=None,
        help=f"Ollama context tokens (default: {DEFAULT_NUM_CTX})",
    )
    parser.add_argument(
        "--num-batch",
        type=int,
        default=None,
        help="Ollama prompt tokens per batch (default: agents/agent.py's OLLAMA_NUM_BATCH, 4096, "
        "set for a model mostly in RAM). A model that fits the GPU wants 512: a large batch's "
        "buffer can push layers off the GPU",
    )
    parser.add_argument(
        "--output", type=Path, default=None, help="Write the JSON report here (default: stdout)"
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    return parser.parse_args()


def _log_summary(
    report: TaskReport,
) -> None:
    summary = {
        "overall": report.overall.model_dump(),
        "run_completion": report.run_completion,
        "splits": {name: s.completion for name, s in report.splits.items()},
        "groups": {name: s.completion for name, s in report.groups.items()},
        "goal_seen": {name: s.completion for name, s in report.goal_seen.items()},
    }
    logger.info(f"Arm {report.arm} whole-task results:\n{json.dumps(summary, indent=2)}")


def _token_fn(
    args: argparse.Namespace,
    schedule: CallerSchedule | None = None,
) -> TokenFn:
    """Return the token supplier: the scheduled caller's, refreshing from client
    credentials, or a fixed file."""
    min_seconds = args.timeout + TOKEN_MARGIN_SECONDS
    if args.caller_credentials:
        sources = [TokenSource(load_client_credentials(p)) for p in args.caller_credentials]
        current = schedule or CallerSchedule({}, 0.0)
        return lambda: sources[current.current].token(min_seconds)
    if args.client_credentials is None:
        token = read_token(args.token_file)
        return lambda: token
    source = TokenSource(load_client_credentials(args.client_credentials))
    return lambda: source.token(min_seconds)


def select_round(
    corpus: Any,
    round_number: int,
    every: int,
    callers: int,
    gap_seconds: float,
) -> tuple[list[Any], frozenset[str], CallerSchedule | None]:
    """Pick a learning-curve round's tasks, ordered so callers take turns.

    Callers are assigned over all rounds' tasks, so a goal keeps its caller from
    round to round however each round is started.

    Returns:
        The tasks, the held-out goal ids, and the schedule (None for one caller).
    """
    held_out = held_out_goals(corpus)
    tasks = round_tasks(corpus, round_number, held_out, every)
    if callers <= 1:
        return tasks, frozenset(held_out), None
    every_round = [t for n in range(1, ROUNDS + 1) for t in round_tasks(corpus, n, held_out, every)]
    caller_of = assign_callers(every_round, callers)
    schedule = CallerSchedule(caller_of, gap_seconds)
    return interleave(tasks, caller_of), frozenset(held_out), schedule


def select_shared_phase(
    corpus: Any,
    phase: str,
    personas: Path,
    callers: int,
    gap_seconds: float,
) -> tuple[list[Any], CallerSchedule]:
    """Pick a shared-test phase's tasks and the schedule that gives each its caller.

    Raises:
        ValueError: There are fewer callers than personas plus the newcomer.
    """
    plan = PersonaPlan.model_validate_json(personas.read_text(encoding="utf-8"))
    needed = len(plan.personas) + 1
    if callers < needed:
        raise ValueError(
            f"The shared test needs {needed} --caller-credentials (each persona and the "
            f"newcomer), got {callers}"
        )
    pick = colleague_tasks if phase == "colleagues" else newcomer_tasks
    tasks, caller_of = pick(corpus, plan)
    return tasks, CallerSchedule(caller_of, gap_seconds)


async def _run(
    args: argparse.Namespace,
) -> TaskReport:
    """Select tasks, build the agent, run and score them."""
    corpus = load_corpus(args.corpus)
    digest, entry = corpus_hash(args.corpus, MANIFEST_FILE)
    if entry is None:
        logger.warning(f"{args.corpus} matches no entry in {MANIFEST_FILE}")
    schedule = None
    held_out: frozenset[str] = frozenset()
    if args.shared_phase is not None:
        if args.personas is None:
            raise ValueError("--shared-phase needs --personas")
        tasks, schedule = select_shared_phase(
            corpus,
            args.shared_phase,
            args.personas,
            len(args.caller_credentials),
            args.caller_gap_seconds,
        )
        logger.warning(f"Shared test, {args.shared_phase}: {len(tasks)} tasks")
    elif args.round is not None:
        tasks, held_out, schedule = select_round(
            corpus, args.round, args.every, len(args.caller_credentials), args.caller_gap_seconds
        )
        logger.warning(f"Round {args.round}: {len(tasks)} tasks, {len(held_out)} goals held out")
    else:
        tasks = select_tasks(corpus, args.split, args.task_id, args.limit, args.every)
    logger.warning(f"Running {len(tasks)} tasks x {args.repeats} repeats with {args.model}")
    model_digest = None
    if args.provider == "ollama":
        model_digest = ollama_digest(load_eval_agent().ollama_base_url(), args.model)
    num_ctx = args.num_ctx or DEFAULT_NUM_CTX[args.client]
    token_fn = _token_fn(args, schedule)
    if args.client == "gateway":
        agent, prompt = await build_gateway_agent(
            args.provider,
            args.model,
            args.registry_url,
            token_fn,
            args.max_steps,
            num_ctx,
            args.num_batch,
        )
    else:
        agent = build_langgraph_agent(
            args.provider,
            args.model,
            args.registry_url,
            token_fn,
            args.max_steps,
            num_ctx,
            args.num_batch,
        )
        prompt = EVAL_SYSTEM_PROMPT
    results = await run_tasks(
        tasks,
        agent,
        CallLog(args.call_log),
        args.repeats,
        args.timeout,
        args.pause_seconds,
        schedule,
        args.round,
        held_out,
    )
    if schedule is not None:
        logger.info(f"Callers waited {schedule.waited_seconds:.0f}s in all to keep tasks apart")
    return build_report(
        results,
        arm=args.arm,
        generated_at=datetime.now(UTC),
        registry_url=args.registry_url,
        provider=args.provider,
        model=args.model,
        model_digest=model_digest,
        corpus_sha256=digest,
        split=_split_label(args),
        repeats=args.repeats,
        system_prompt=prompt,
    )


def _split_label(
    args: argparse.Namespace,
) -> str:
    if args.shared_phase is not None:
        return f"shared {args.shared_phase}"
    return f"round {args.round}" if args.round is not None else args.split


def main() -> int:
    """Run, score and report; return the process exit code."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    logger.info(
        f"Configuration:\n{json.dumps({k: str(v) for k, v in vars(args).items()}, indent=2)}"
    )
    started = time.perf_counter()
    try:
        report = asyncio.run(_run(args))
    except (HarnessError, FileNotFoundError, ValueError) as error:
        logger.error(str(error))
        return 1
    _log_summary(report)
    text = report.model_dump_json(indent=2)
    if args.output is None:
        print(text)
    else:
        args.output.write_text(text + "\n", encoding="utf-8")
        logger.info(f"Wrote {args.output}")
    elapsed = time.perf_counter() - started
    logger.info(f"Finished in {int(elapsed // 60)} min {elapsed % 60:.1f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Run AppWorld tasks with the gateway agent and score them by end state.

For each task the runner loads the task's world through AppWorld's
environment server (running in Docker), gives the task to the eval's gateway
agent (the same client as every other run: the gateway's MCP tools plus
``invoke_mcp_tool``), then asks the environment server to evaluate. AppWorld's
evaluation checks the end state of every app's database, including changes
the task did not ask for, so a task passes only if the world ends right.

The agent reaches AppWorld's apps the way it reaches any server: it finds them
by searching the registry, where ``appworld_corpus.py`` registered one server
per app, and calls them through the gateway; ``appworld_bridge.py`` turns those
calls into AppWorld API requests.

The task prompt gives what AppWorld gives every agent: who the user is, the
date and the instruction, and that the supervisor app holds the user's
passwords, addresses and cards and takes the final ``complete_task`` call.

AppWorld's data may be redistributed only in encrypted form. The output file
holds measures only (no instruction, answer or API output) and still belongs
in the git-ignored scratchpad; reports keep to task ids and totals.

Usage:
    uv run python scripts/graph/appworld_run.py --split dev --limit 20 \\
        --caller-credentials ../brain-eval/.oauth-tokens/eval-caller-23.json \\
        --gateway-path /airegistry-tools --label tool-level \\
        --output .scratchpad/appworld/runs/pilot-tool-level.jsonl
"""

import argparse
import asyncio
import json
import logging
import os
import sys
import time
import urllib.request
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from brain_eval.auth import (  # noqa: E402
    TokenSource,
    load_client_credentials,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_ENV_URL: str = "http://127.0.0.1:9001"
# The API server as the environment container reaches it on the Docker network.
DEFAULT_APIS_URL: str = "http://appworld-apis:9000"
DEFAULT_DATA_DIR: Path = Path(".scratchpad/appworld/root/data")
DEFAULT_MODEL: str = "gemma4:12b"
DEFAULT_MAX_STEPS: int = 60
DEFAULT_TIMEOUT_SECONDS: float = 900.0
DEFAULT_NUM_CTX: int = 32768
ENV_TIMEOUT_SECONDS: int = 600
# Keycloak's tokens live 300 s and a task can run longer, so a task's token is
# refreshed every minute while it runs, always with at least two minutes left.
TOKEN_MIN_SECONDS: int = 120
TOKEN_REFRESH_SECONDS: float = 60.0
SAVE_CODE: str = "pass"
TASK_PROMPT: str = """I am {first_name} {last_name} (email {email}, phone {phone_number}). It is now {datetime}.

{instruction}

My supervisor app has my account passwords, addresses and payment cards. An app tool that needs an access_token gets one from that app's login tool, with my email or phone number as username and the app's password from the supervisor app. When you are done, call the supervisor app's complete_task: give the answer if the task asks for one, otherwise call it without an answer."""


def _post(
    url: str,
    body: dict[str, Any],
) -> dict[str, Any]:
    request = urllib.request.Request(  # noqa: S310 - local environment server
        url,
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=ENV_TIMEOUT_SECONDS) as response:  # nosec B310 - local eval server
        return json.load(response)


def task_ids(
    data_dir: Path,
    split: str,
    offset: int,
    limit: int,
) -> list[str]:
    """The split's task ids, in AppWorld's order, sliced."""
    ids = (data_dir / "datasets" / f"{split}.txt").read_text(encoding="utf-8").split()
    ids = ids[offset:]
    return ids[:limit] if limit else ids


def task_prompt(
    loaded: dict[str, Any],
) -> str:
    """The user message for one loaded task."""
    return TASK_PROMPT.format(
        instruction=loaded["instruction"], datetime=loaded["datetime"], **loaded["supervisor"]
    )


def measures(
    run: Any,
    evaluation: dict[str, Any],
    seconds: float,
) -> dict[str, Any]:
    """One task's measures, with no task content."""
    passes = len(evaluation.get("passes") or [])
    failures = len(evaluation.get("failures") or [])
    return {
        "success": bool(evaluation.get("success")),
        "difficulty": evaluation.get("difficulty"),
        "tests": evaluation.get("num_tests"),
        "passed_tests": passes,
        "failed_tests": failures,
        "seconds": round(seconds, 2),
        "steps": run.steps if run else None,
        "searches": len(run.searches) if run else None,
        "tool_calls": len(run.invocations) if run else None,
        "servers_called": sorted({c.split("/", 1)[0] for c in run.invocations}) if run else [],
        "prompt_tokens": run.prompt_tokens if run else None,
        "max_prompt_tokens": run.max_prompt_tokens if run else None,
        "error": (run.error if run else "no run") or None,
    }


async def _refresh_token(
    token_fn: Any,
) -> None:
    """Keep the agent's token fresh while a task runs."""
    from brain_eval.run_tasks import load_eval_agent

    agent_module = load_eval_agent()
    while True:
        await asyncio.sleep(TOKEN_REFRESH_SECONDS)
        agent_module.agent_settings.auth_token = await asyncio.to_thread(token_fn)


async def _run_one(
    agent_fn: Any,
    token_fn: Any,
    args: argparse.Namespace,
    task_id: str,
) -> dict[str, Any]:
    loaded = _post(
        f"{args.env_url}/initialize",
        {"task_id": task_id, "experiment_name": args.label, "remote_apis_url": args.apis_url},
    )["output"]
    started = time.perf_counter()
    run = None
    refresher = asyncio.create_task(_refresh_token(token_fn))
    try:
        run = await asyncio.wait_for(agent_fn(task_prompt(loaded)), timeout=args.timeout)
    except TimeoutError:
        logger.warning(f"{task_id}: timed out after {args.timeout:.0f} s")
    except Exception as error:
        # A model fault (for example Ollama stopping a looping reply) fails the
        # task, not the run.
        logger.error(f"{task_id}: agent failed: {type(error).__name__}: {error}")
    finally:
        refresher.cancel()
    seconds = time.perf_counter() - started
    try:
        # AppWorld writes a task's final databases to disk only at the end of its
        # own code step, and the evaluator reads them from disk. Calls through the
        # bridge never run that step, so one empty step saves the end state.
        _post(f"{args.env_url}/execute", {"task_id": task_id, "code": SAVE_CODE})
        evaluation = _post(
            f"{args.env_url}/evaluate", {"task_id": task_id, "suppress_errors": True}
        )["output"]
    finally:
        _post(f"{args.env_url}/close", {"task_id": task_id})
    return {"task_id": task_id, "label": args.label, **measures(run, evaluation, seconds)}


async def _run(
    args: argparse.Namespace,
) -> int:
    os.environ["EVAL_GATEWAY_SERVER_PATH"] = args.gateway_path
    from brain_eval import gateway_client
    from brain_eval.run_tasks import build_gateway_agent

    gateway_client.GATEWAY_SERVER_PATH = args.gateway_path
    # Finding 17: full answers outgrow the local model's context on this corpus.
    gateway_client.HIDE_SERVER_TOOLS = not args.show_server_tools
    source = TokenSource(load_client_credentials(args.caller_credentials))

    def token_fn() -> str:
        return source.token(TOKEN_MIN_SECONDS)

    agent_fn, _ = await build_gateway_agent(
        "ollama",
        args.model,
        args.registry_url,
        token_fn,
        args.max_steps,
        args.num_ctx,
        args.num_batch,
    )
    ids = task_ids(args.data_dir, args.split, args.offset, args.limit)
    done = set()
    if args.output.exists():
        done = {json.loads(line)["task_id"] for line in args.output.read_text("utf-8").splitlines()}
    logger.info(f"{args.label}: {len(ids)} {args.split} tasks, {len(done)} already done")
    passed = 0
    for number, task_id in enumerate(ids, 1):
        if task_id in done:
            continue
        result = await _run_one(agent_fn, token_fn, args, task_id)
        passed += result["success"]
        with args.output.open("a", encoding="utf-8") as out:
            out.write(json.dumps(result) + "\n")
        logger.info(
            f"{args.label} {number}/{len(ids)} {task_id}: success={result['success']} "
            f"tests {result['passed_tests']}/{result['tests']}, {result['searches']} searches, "
            f"{result['tool_calls']} calls, {result['seconds']:.0f} s"
        )
    logger.info(f"{args.label}: {passed} passed this session")
    return 0


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Run AppWorld tasks with the gateway agent (eval only)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--split", required=True, help="dev, train, test_normal, ...")
    parser.add_argument("--offset", type=int, default=0)
    parser.add_argument("--limit", type=int, default=0, help="0 runs every task")
    parser.add_argument(
        "--label", required=True, help="Experiment name for AppWorld and the output"
    )
    parser.add_argument("--gateway-path", default="/airegistry-tools")
    parser.add_argument(
        "--show-server-tools",
        action="store_true",
        help="Show the agent each server's keyword-matched tools (hidden by default)",
    )
    parser.add_argument("--caller-credentials", type=Path, required=True)
    parser.add_argument("--registry-url", default="http://localhost")
    parser.add_argument("--env-url", default=DEFAULT_ENV_URL)
    parser.add_argument("--apis-url", default=DEFAULT_APIS_URL)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--num-ctx", type=int, default=DEFAULT_NUM_CTX)
    parser.add_argument("--num-batch", type=int, default=512)
    parser.add_argument("--max-steps", type=int, default=DEFAULT_MAX_STEPS)
    parser.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_SECONDS)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--debug", action="store_true")
    return parser.parse_args()


def main() -> int:
    """Run the tasks and append one line of measures per task."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    started = time.time()
    code = asyncio.run(_run(args))
    elapsed = time.time() - started
    logger.info(f"Completed in {int(elapsed // 60)} minutes and {elapsed % 60:.1f} seconds")
    return code


if __name__ == "__main__":
    sys.exit(main())

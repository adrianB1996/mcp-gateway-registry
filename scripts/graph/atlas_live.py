#!/usr/bin/env python3
"""Run the MCP-Atlas test live, through the gateway, as one fresh caller.

Phases (fixed in ``eval_docs/kg-ontology-search/plan.md``, "Live test"):

1. ``history``: for each history task, ``search_registry`` once per step with the
   request as the use case, then the task's tool calls through the gateway to
   the fake servers, then a pause longer than the registry's idle gap so the
   memory's chain rule keeps tasks apart. Resumable.
2. ``learn``: one learning pass (``POST /api/brain/learn``).
3. ``test``: for each test task, ``search_registry`` for the whole request and for
   each step, with the request as the use case. No tool calls. Resumable.
4. ``runs``: turn the test responses into run files for ``atlas_score.py``.

Needs the real registry loaded, the fake servers serving it, and a caller with
no past records.

Usage:
    uv run python scripts/graph/atlas_live.py history
    uv run python scripts/graph/atlas_live.py learn
    uv run python scripts/graph/atlas_live.py test
    uv run python scripts/graph/atlas_live.py runs
"""

import argparse
import asyncio
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

import httpx  # noqa: E402
from brain_eval.auth import (  # noqa: E402
    TokenSource,
    load_client_credentials,
)
from brain_eval.gateway_client import gateway_url  # noqa: E402

from graph.atlas_search import (  # noqa: E402
    ATLAS_DIR,
    MAX_QUERY_CHARS,
    PER_STEP,
    merge_round_robin,
)
from graph.registry_corpus import registry_name  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

LIVE_DIR: Path = ATLAS_DIR / "live"
STEP_PAUSE_SECONDS: float = 1.0
# Longer than the registry's BRAIN_IDLE_SECONDS (30), so each task's chain closes.
TASK_PAUSE_SECONDS: float = 35.0
TOKEN_MIN_SECONDS: int = 120
LEARN_TIMEOUT_SECONDS: float = 600.0
DEFAULT_CREDENTIALS: Path = (
    _REPO_ROOT.parent / "brain-eval" / ".oauth-tokens" / "eval-caller-12.json"
)


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Authorization": f"Bearer {token}"}


def _done(path: Path) -> set[str]:
    if not path.exists():
        return set()
    return {json.loads(line)["id"] for line in path.read_text(encoding="utf-8").splitlines()}


def _append(path: Path, record: dict) -> None:
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record) + "\n")


async def _search(
    agent: Any,
    registry_url: str,
    token: str,
    query: str,
    use_case: str,
) -> dict:
    text = await agent._invoke_via_http(
        gateway_url(registry_url),
        _headers(token),
        "search_registry",
        {"query": query[:MAX_QUERY_CHARS], "use_case": use_case},
    )
    return json.loads(text)


async def _call(
    agent: Any,
    registry_url: str,
    token: str,
    tool_id: str,
) -> bool:
    """Call one snapshot tool (``/atlas/server/tool``) through the gateway."""
    server_id, tool = tool_id.rsplit("/", 1)
    url = f"{registry_url.rstrip('/')}/{registry_name(server_id)}/mcp"
    try:
        await agent._invoke_via_http(url, _headers(token), tool, {})
        return True
    except Exception as error:
        logger.warning(f"Call {tool_id} failed: {error}")
        return False


async def run_history(args: argparse.Namespace, tasks: list[dict], steps: dict) -> None:
    """Search per step, call the task's tools, pause; one task at a time."""
    from brain_eval.run_tasks import load_eval_agent

    agent = load_eval_agent()
    source = TokenSource(load_client_credentials(args.client_credentials))
    progress = LIVE_DIR / "history.jsonl"
    done = _done(progress)
    todo = [task for task in tasks if task["split"] == "history" and task["id"] not in done]
    logger.info(f"History: {len(done)} done, {len(todo)} to go")
    for index, task in enumerate(todo, start=1):
        token = source.token(TOKEN_MIN_SECONDS)
        use_case = task["prompt"][:MAX_QUERY_CHARS]
        for step in steps[task["id"]]:
            await _search(agent, args.registry_url, token, step, use_case)
            await asyncio.sleep(STEP_PAUSE_SECONDS)
        made = 0
        for tool_id in task["calls"]:
            made += await _call(agent, args.registry_url, token, tool_id)
            await asyncio.sleep(STEP_PAUSE_SECONDS)
        _append(progress, {"id": task["id"], "calls": len(task["calls"]), "made": made})
        if index % 10 == 0:
            logger.info(f"[{index}/{len(todo)}] history tasks")
        await asyncio.sleep(TASK_PAUSE_SECONDS)


async def run_test(args: argparse.Namespace, tasks: list[dict], steps: dict) -> None:
    """Search the whole request and each step; keep the raw responses."""
    from brain_eval.run_tasks import load_eval_agent

    agent = load_eval_agent()
    source = TokenSource(load_client_credentials(args.client_credentials))
    progress = LIVE_DIR / "test.jsonl"
    done = _done(progress)
    todo = [task for task in tasks if task["split"] == "test" and task["id"] not in done]
    logger.info(f"Test: {len(done)} done, {len(todo)} to go")
    for index, task in enumerate(todo, start=1):
        token = source.token(TOKEN_MIN_SECONDS)
        use_case = task["prompt"][:MAX_QUERY_CHARS]
        whole = await _search(agent, args.registry_url, token, use_case, use_case)
        per_step = [
            await _search(agent, args.registry_url, token, step, use_case)
            for step in steps[task["id"]]
        ]
        _append(progress, {"id": task["id"], "whole": whole, "steps": per_step})
        if index % 25 == 0:
            logger.info(f"[{index}/{len(todo)}] test tasks")


def run_learn(args: argparse.Namespace) -> None:
    """One learning pass, as the caller; the result is kept beside the runs."""
    source = TokenSource(load_client_credentials(args.client_credentials))
    url = f"{args.registry_url.rstrip('/')}/api/brain/learn"
    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {source.token(60)}"},
        timeout=LEARN_TIMEOUT_SECONDS,
    )
    response.raise_for_status()
    (LIVE_DIR / "learn.json").write_text(json.dumps(response.json(), indent=2) + "\n")
    logger.info(f"Learned:\n{json.dumps(response.json(), indent=2)}")


def _views(
    response: dict,
    id_map: dict[str, str],
    skill_tools: dict[str, list[str]],
) -> dict[str, list[str]]:
    """What an agent sees from one search: tools; plus memory; plus the top skill's tools."""

    def snapshot_id(route: str, tool: str) -> str:
        key = f"{route.strip('/')}/{tool}"
        return id_map.get(key, f"unmapped:{key}")

    tools = [snapshot_id(t["server_path"], t["tool_name"]) for t in response.get("tools", [])]
    remembered = [
        snapshot_id(ref["route"], ref["tool"])
        for entry in response.get("worked_before") or []
        for ref in entry.get("tools", [])
    ]
    skills = [s.get("skill_name") or s.get("path", "") for s in response.get("skills", [])]
    top_skill = skill_tools.get(skills[0].strip("/").split("/")[-1], []) if skills else []
    return {
        "tool-level": tools[:PER_STEP],
        "memory": list(dict.fromkeys(remembered + tools))[:PER_STEP],
        "memory-skill": list(dict.fromkeys(remembered + top_skill + tools))[:PER_STEP],
        "skills": skills,
    }


def write_runs(args: argparse.Namespace) -> None:
    """Write one run file per view, in ``atlas_search.py``'s format."""
    id_map = json.loads((ATLAS_DIR / "registry-ids.json").read_text(encoding="utf-8"))
    skills = json.loads((ATLAS_DIR / "skills.json").read_text(encoding="utf-8"))
    skill_tools = {s["name"]: ["/atlas/" + t for t in s["tools"]] for s in skills}
    records = [
        json.loads(line)
        for line in (LIVE_DIR / "test.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    for view in ("tool-level", "memory", "memory-skill"):
        results = {}
        for record in records:
            whole = _views(record["whole"], id_map, skill_tools)
            per_step = [_views(r, id_map, skill_tools) for r in record["steps"]]
            results[record["id"]] = {
                "whole": whole[view],
                "whole_skills": whole["skills"],
                "steps": merge_round_robin([v[view] for v in per_step]),
                "step_skills": merge_round_robin([v["skills"] for v in per_step]),
            }
        output = {"settings": {"side": f"live {view}", "split": "test"}, "results": results}
        path = ATLAS_DIR / f"run-live-{view}.json"
        path.write_text(json.dumps(output, indent=1) + "\n", encoding="utf-8")
        logger.info(f"Wrote {len(results)} tasks to {path}")


def main() -> int:
    """Run one phase."""
    parser = argparse.ArgumentParser(
        description="Run the MCP-Atlas test live through the gateway",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("phase", choices=["history", "learn", "test", "runs"])
    parser.add_argument("--registry-url", default="http://localhost")
    parser.add_argument("--client-credentials", type=Path, default=DEFAULT_CREDENTIALS)
    args = parser.parse_args()

    LIVE_DIR.mkdir(parents=True, exist_ok=True)
    start = time.time()
    tasks = json.loads((ATLAS_DIR / "tasks.json").read_text(encoding="utf-8"))["tasks"]
    steps = json.loads((ATLAS_DIR / "steps.json").read_text(encoding="utf-8"))
    if args.phase == "history":
        asyncio.run(run_history(args, tasks, steps))
    elif args.phase == "test":
        asyncio.run(run_test(args, tasks, steps))
    elif args.phase == "learn":
        run_learn(args)
    else:
        write_runs(args)
    logger.info(f"Phase {args.phase} took {time.time() - start:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

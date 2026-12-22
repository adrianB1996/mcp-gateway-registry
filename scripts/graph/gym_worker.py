#!/usr/bin/env python3
"""Run EnterpriseOps-Gym tools and checks from inside a container that holds no secrets.

It is the only way to reach the benchmark's servers, which sit on a Docker network with
no internet access. The benchmark's own client and check code runs here, not on the host.
``gym_service.py`` is its only caller.
"""

import json
import logging
import sys
import types

import uvicorn
from fastapi import FastAPI
from pydantic import BaseModel

sys.path.insert(0, "/bench/src")
# The benchmark imports a model client for its AI judge, which none of our tasks use.
for _name in ("langchain_core", "langchain_core.messages", "benchmark.llm_client"):
    sys.modules[_name] = types.ModuleType(_name)
sys.modules["langchain_core.messages"].HumanMessage = object
sys.modules["langchain_core.messages"].SystemMessage = object
sys.modules["benchmark.llm_client"].LLMClient = object
sys.modules["benchmark.llm_client"].get_text_content = str

from benchmark.mcp_client import (  # noqa: E402
    MCPClient,
    create_database_from_file,
    delete_database,
)
from benchmark.models import VerifierConfig  # noqa: E402
from benchmark.verifier import VerifierEngine  # noqa: E402

logging.basicConfig(level=logging.WARNING)
app = FastAPI()
with open("/bench/tasks/tasks.json", encoding="utf-8") as _handle:
    TASKS: dict[str, dict] = {task["task_id"]: task for task in json.load(_handle)}
OPEN: dict[str, tuple[dict, MCPClient]] = {}


class CallRequest(BaseModel):
    """One tool call in one run's database."""

    tool: str
    arguments: dict = {}


def _url(task: dict) -> str:
    return f"http://{task['domain']}:8005"


@app.post("/open/{task_id}")
async def open_database(task_id: str) -> dict:
    """Give a run its own fresh copy of the task's database."""
    task = TASKS[task_id]
    server = task["gym_servers_config"][0]
    database = create_database_from_file(_url(task), "/bench/dbs/" + server["seed_database_file"])
    client = MCPClient(
        base_url=_url(task),
        mcp_endpoint="/mcp",
        database_id=database,
        context=server.get("context") or {},
    )
    await client.connect()
    OPEN[database] = (task, client)
    return {"database": database}


@app.post("/call/{database}")
async def call(database: str, request: CallRequest) -> dict:
    """Call a tool and return its text."""
    _, client = OPEN[database]
    try:
        reply = await client.call_tool(request.tool, request.arguments)
    except Exception as error:  # the agent should see any failure as the tool's reply
        return {"text": f"Error: {error}", "error": True}
    result = reply.get("result") or {}
    text = "\n".join(part.get("text", "") for part in result.get("content") or [])
    return {
        "text": text or json.dumps(reply.get("error") or result),
        "error": bool(result.get("isError") or reply.get("error")),
    }


@app.post("/close/{database}")
async def close(database: str) -> dict:
    """Run the task's checks on the final database, then delete it."""
    task, client = OPEN.pop(database)
    server = task["gym_servers_config"][0]
    engine = VerifierEngine({server["mcp_server_name"]: client}, None)
    checks = []
    for verifier in task["verifiers"]:
        result = await engine.execute_verifier(
            VerifierConfig(**verifier),
            {},
            database,
            server.get("context"),
            server["mcp_server_name"],
        )
        checks.append({"passed": bool(result["passed"]), "error": result.get("error")})
    delete_database(_url(task), database)
    return {"checks": checks}


if __name__ == "__main__":
    # Inside a container; the port is published on the host's 127.0.0.1 only.
    uvicorn.run(app, host="0.0.0.0", port=8770, log_level="warning")  # nosec B104 - container only

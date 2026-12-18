"""The eval agent as a generic client of the gateway's MCP server.

The gateway serves clients nobody here controls, such as Claude, ChatGPT and
Copilot. They connect to the gateway's MCP server (``servers/mcpgw``) and get
its tools, with the gateway's own names and descriptions, and its server
instructions. Nothing else tells them how to search. So an improvement counts
only if it works through that surface, and the eval agent must see exactly
that surface to measure it (finding 29).

This module builds the agent's tools from the gateway at run time:

- Every tool the gateway's MCP server lists, called through the gateway as any
  MCP client would.
- One stand-in, ``invoke_mcp_tool`` from ``agents/agent.py``, for calling a tool
  on a server the agent discovered. A real client would add that server to its
  configuration first, which a run cannot do task by task.

The prompt is neutral: who the agent works for, that it cannot ask questions,
the stand-in, and the server's instructions where clients such as Claude Code
put them. It says nothing about how to search.
"""

import json
import logging
import os
from types import ModuleType
from typing import Any

from langchain_core.tools import BaseTool, StructuredTool

logger = logging.getLogger(__name__)

# The gateway's MCP server as registered in the registry; nginx routes it. Graph
# search runs swap in a copy of the same server, registered under another path,
# whose registry address points at scripts/graph/graph_service.py.
GATEWAY_SERVER_PATH: str = os.getenv("EVAL_GATEWAY_SERVER_PATH", "/airegistry-tools")
GATEWAY_SERVER_NAME: str = "AI Registry"
# The registry attaches to each server in a search answer every tool whose text
# holds a query word, with its input schema. On large corpora one answer then
# outgrows a local model's context (finding 17), so a run can hide those
# per-server lists from the model. The answer's own top tools list stays. The
# registry and graph are unchanged; this is what the agent is shown.
HIDE_SERVER_TOOLS: bool = os.getenv("EVAL_HIDE_SERVER_TOOLS", "false").lower() == "true"
CLIENT_PROMPT: str = """You are an assistant working for a user at a company. You are connected to the company's AI Registry, an MCP server whose tools you can call. To call a tool on another MCP server, call invoke_mcp_tool with that server's path, the tool's name and its arguments.

Complete the user's request. Do not ask the user questions; make reasonable assumptions for anything missing. The current UTC time is {current_utc_time}.

# MCP server instructions

## {server_name}
{instructions}"""


class GatewayError(RuntimeError):
    """The gateway's MCP server could not be reached or listed."""


def gateway_url(
    registry_url: str,
) -> str:
    """Return the gateway MCP server's streamable HTTP endpoint."""
    return f"{registry_url.rstrip('/')}{GATEWAY_SERVER_PATH}/mcp"


def _headers(
    token: str,
) -> dict[str, str]:
    """Return the headers invoke_mcp_tool sends through the gateway."""
    return {"Authorization": f"Bearer {token}", "X-Authorization": f"Bearer {token}"}


def client_prompt(
    instructions: str,
) -> str:
    """Return the prompt template with the server's instructions filled in.

    ``{current_utc_time}`` is left for the runner to fill per run.
    """
    escaped = instructions.replace("{", "{{").replace("}", "}}")
    return CLIENT_PROMPT.replace("{server_name}", GATEWAY_SERVER_NAME).replace(
        "{instructions}", escaped
    )


def hide_server_tools(
    result: str,
) -> str:
    """Drop each server's ``matching_tools`` from a search answer.

    Anything that is not a JSON object with a ``servers`` list is returned as is.
    """
    try:
        answer = json.loads(result)
    except (TypeError, ValueError):
        return result
    if not isinstance(answer, dict) or not isinstance(answer.get("servers"), list):
        return result
    for server in answer["servers"]:
        if isinstance(server, dict):
            server.pop("matching_tools", None)
    return json.dumps(answer)


def _gateway_tool(
    eval_agent: ModuleType,
    registry_url: str,
    name: str,
    description: str,
    input_schema: dict[str, Any],
) -> BaseTool:
    """Wrap one gateway tool so a call goes through the gateway with the run's token."""

    async def _call(**arguments: Any) -> str:
        # The runner refreshes this token before every task.
        token = eval_agent.agent_settings.auth_token
        try:
            result = await eval_agent._invoke_via_http(
                gateway_url(registry_url), _headers(token), name, arguments
            )
        except Exception as error:
            logger.error(f"Gateway tool {name} failed: {error}")
            return f"Error calling {name}: {error}"
        return hide_server_tools(result) if HIDE_SERVER_TOOLS else result

    return StructuredTool.from_function(
        coroutine=_call,
        name=name,
        description=description,
        args_schema=input_schema or {"type": "object", "properties": {}},
    )


async def load_gateway(
    eval_agent: ModuleType,
    registry_url: str,
    token: str,
) -> tuple[list[BaseTool], str]:
    """List the gateway's MCP tools and read its server instructions.

    Args:
        eval_agent: The loaded ``agents/agent.py`` module, for its MCP client.
        registry_url: The registry's base URL; nginx serves the gateway under it.
        token: A bearer token for the gateway.

    Returns:
        The gateway's tools as LangChain tools, and its instructions.

    Raises:
        GatewayError: The gateway could not be reached, or listed no tools.
    """
    url = gateway_url(registry_url)
    try:
        async with eval_agent.httpx2.AsyncClient(headers=_headers(token)) as http_client:
            transport = eval_agent.streamable_http_client(url, http_client=http_client)
            async with eval_agent.Client(transport, mode="auto") as client:
                listed = await client.list_tools()
                instructions = client.instructions or ""
    except Exception as error:
        raise GatewayError(f"Could not list the gateway's tools at {url}: {error}") from error
    tools = [
        _gateway_tool(
            eval_agent, registry_url, tool.name, tool.description or "", tool.input_schema
        )
        for tool in getattr(listed, "tools", listed)
    ]
    if not tools:
        raise GatewayError(f"The gateway at {url} listed no tools")
    logger.info(f"Gateway tools: {[tool.name for tool in tools]}")
    return tools, instructions

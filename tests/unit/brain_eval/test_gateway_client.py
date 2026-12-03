"""Unit tests for scripts/brain_eval/gateway_client.py."""

from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from brain_eval import gateway_client
from brain_eval.gateway_client import GatewayError, client_prompt, gateway_url, load_gateway

pytestmark = pytest.mark.unit


class _FakeClient:
    """Stands in for the MCP SDK Client: async context manager with list_tools."""

    def __init__(self, tools, instructions="Start with search_registry {x}."):
        self._tools = tools
        self.instructions = instructions

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def list_tools(self):
        return SimpleNamespace(tools=self._tools)


class _FakeHttp:
    def __init__(self, headers):
        self.headers = headers

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False


def _agent_module(tools=(), fail=False):
    def make_client(transport, mode):
        if fail:
            raise ConnectionError("refused")
        return _FakeClient(list(tools))

    return SimpleNamespace(
        httpx2=SimpleNamespace(AsyncClient=_FakeHttp),
        streamable_http_client=lambda url, http_client: url,
        Client=make_client,
        agent_settings=SimpleNamespace(auth_token="TOKEN"),
        _invoke_via_http=AsyncMock(return_value="{}"),
    )


def _tool(name):
    return SimpleNamespace(
        name=name,
        description=f"{name} description",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}}},
    )


def test_the_gateway_is_reached_through_the_registry():
    assert gateway_url("http://localhost/") == "http://localhost/airegistry-tools/mcp"


def test_the_prompt_carries_the_instructions_and_says_nothing_about_searching():
    template = client_prompt("Start with search_registry {literal braces}.")

    prompt = template.format(current_utc_time="2026-11-30")

    assert "Start with search_registry {literal braces}." in prompt
    assert "2026-11-30" in prompt
    head = prompt.split("# MCP server instructions")[0]
    assert "search_registry" not in head


@pytest.mark.asyncio
async def test_lists_the_gateways_tools_with_their_own_names_and_descriptions():
    module = _agent_module([_tool("search_registry"), _tool("get_skill_content")])

    tools, instructions = await load_gateway(module, "http://localhost", "TOKEN")

    assert [tool.name for tool in tools] == ["search_registry", "get_skill_content"]
    assert tools[0].description == "search_registry description"
    assert instructions.startswith("Start with search_registry")


@pytest.mark.asyncio
async def test_a_tool_call_goes_through_the_gateway_with_the_current_token():
    module = _agent_module([_tool("search_registry")])
    tools, _ = await load_gateway(module, "http://localhost", "OLD")
    module.agent_settings.auth_token = "FRESH"

    await tools[0].ainvoke({"query": "refund"})

    url, headers, name, arguments = module._invoke_via_http.await_args.args
    assert url == "http://localhost/airegistry-tools/mcp"
    assert headers["Authorization"] == "Bearer FRESH"
    assert (name, arguments) == ("search_registry", {"query": "refund"})


@pytest.mark.asyncio
async def test_a_failed_tool_call_is_returned_to_the_agent_as_text():
    module = _agent_module([_tool("search_registry")])
    module._invoke_via_http = AsyncMock(side_effect=RuntimeError("502"))
    tools, _ = await load_gateway(module, "http://localhost", "TOKEN")

    assert (await tools[0].ainvoke({"query": "x"})).startswith("Error calling search_registry")


@pytest.mark.asyncio
@pytest.mark.parametrize("module", [_agent_module(fail=True), _agent_module(tools=[])])
async def test_an_unreachable_or_empty_gateway_stops_the_run(module):
    with pytest.raises(GatewayError):
        await load_gateway(module, "http://localhost", "TOKEN")


def test_the_gateway_path_matches_the_registered_server():
    """The gateway's MCP server registers itself at this path in the local stack."""
    assert gateway_client.GATEWAY_SERVER_PATH == "/airegistry-tools"

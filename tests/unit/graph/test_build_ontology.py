"""Unit tests for scripts/graph/build_ontology.py, with a fake model client."""

import json

import pytest
from graph import build_ontology
from graph.snapshot import (
    SnapshotServer,
    SnapshotTool,
)

from registry.graph.models import ServerExtraction

pytestmark = pytest.mark.unit


def _server() -> SnapshotServer:
    tools = [
        SnapshotTool(
            id="/billing/refund",
            name="refund",
            description="Refund a payment.",
            input_schema={"properties": {"payment_id": {"type": "string"}}},
        ),
        SnapshotTool(
            id="/billing/get_invoice", name="get_invoice", description="Get one.", input_schema={}
        ),
    ]
    return SnapshotServer(
        id="/billing",
        name="billing",
        title="Billing",
        description="Payments.",
        tags=[],
        tools=tools,
    )


def _reply(tool_names: list[str]) -> str:
    return json.dumps(
        {
            "system": "Billing",
            "capabilities": ["payments"],
            "domain": "finance",
            "tools": [
                {"tool_name": name, "actions": ["do thing"], "effect": "reads"}
                for name in tool_names
            ],
        }
    )


class _FakeClient:
    def __init__(self, replies: list[str]) -> None:
        self.model = "fake"
        self.replies = list(replies)
        self.calls = 0

    def chat_json(self, instructions: str, prompt: str, schema: dict) -> str:
        self.calls += 1
        return self.replies.pop(0)


def _extract_server(client, tmp_path):
    server = _server()
    return build_ontology._extract(
        client,
        tmp_path,
        "server",
        build_ontology.SERVER_INSTRUCTIONS,
        build_ontology.server_prompt(server),
        ServerExtraction,
        check=lambda reply: build_ontology.check_server_reply(server, reply),
    )


class TestBuilder:
    """Prompt, checks, retries and the cache."""

    def test_prompt_lists_every_tool_with_its_parameters(self):
        prompt = build_ontology.server_prompt(_server())
        assert "- refund(payment_id): Refund a payment." in prompt
        assert "- get_invoice(): Get one." in prompt

    def test_cache_key_changes_with_the_model(self):
        assert build_ontology.cache_key("a", "server", "p") != build_ontology.cache_key(
            "b", "server", "p"
        )

    def test_reply_missing_a_tool_is_retried(self, tmp_path):
        client = _FakeClient([_reply(["refund"]), _reply(["refund", "get_invoice"])])
        reply, stats = _extract_server(client, tmp_path)
        assert stats == {"cached": False, "attempts": 2}
        assert [tool.tool_name for tool in reply.tools] == ["refund", "get_invoice"]

    def test_invalid_json_on_every_attempt_fails(self, tmp_path):
        client = _FakeClient(["not json"] * build_ontology.MAX_ATTEMPTS)
        with pytest.raises(build_ontology.ExtractionError, match="no valid reply"):
            _extract_server(client, tmp_path)
        assert not list(tmp_path.iterdir())

    def test_second_run_reads_the_cache(self, tmp_path):
        _extract_server(_FakeClient([_reply(["refund", "get_invoice"])]), tmp_path)
        client = _FakeClient([])
        _, stats = _extract_server(client, tmp_path)
        assert stats == {"cached": True, "attempts": 0}
        assert client.calls == 0

    def test_server_schema_allows_only_the_servers_tool_names(self):
        schema = build_ontology.server_schema(_server())
        tool_name = schema["$defs"]["ToolExtraction"]["properties"]["tool_name"]
        assert tool_name["enum"] == ["refund", "get_invoice"]
        assert schema["properties"]["tools"]["minItems"] == 2
        assert schema["properties"]["tools"]["maxItems"] == 2

    def test_domain_outside_the_list_is_rejected(self):
        reply = json.loads(_reply(["refund", "get_invoice"]))
        reply["domain"] = "billing stuff"
        with pytest.raises(ValueError):
            ServerExtraction.model_validate(reply)

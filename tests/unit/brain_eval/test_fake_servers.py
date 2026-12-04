"""Unit tests for scripts/brain_eval/fake_servers.py."""

import json

import httpx2
import pytest
from brain_eval import build_corpus
from brain_eval.fake_servers import (
    CallRecorder,
    build_app,
    build_server,
    canned_result,
    load_corpus,
)
from mcp import Client

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(build_corpus.CORPUS_FILE)


@pytest.fixture
def ledgerline(corpus):
    return next(server for server in corpus.servers if server.name == "ledgerline")


@pytest.fixture
def recorder(tmp_path):
    return CallRecorder(tmp_path / "calls.jsonl")


def _lines(recorder: CallRecorder) -> list[dict]:
    return [json.loads(line) for line in recorder.path.read_text().splitlines()]


def _tool(server, name):
    return next(tool for tool in server.tools if tool.name == name)


def _server(corpus, name):
    return next(server for server in corpus.servers if server.name == name)


class TestCannedResult:
    def test_returns_the_same_result_for_the_same_call(self, ledgerline):
        tool = _tool(ledgerline, "get_account_balance")
        arguments = {"account": "1000", "period": "2026-10"}

        assert canned_result(ledgerline, tool, arguments) == canned_result(
            ledgerline, tool, arguments
        )

    def test_returns_a_different_record_for_different_arguments(self, ledgerline):
        tool = _tool(ledgerline, "get_account_balance")

        first = canned_result(ledgerline, tool, {"account": "1000", "period": "2026-10"})
        second = canned_result(ledgerline, tool, {"account": "2000", "period": "2026-10"})

        assert first["record"]["id"] != second["record"]["id"]

    def test_returns_one_record_of_the_item_type_for_a_single_read(self, corpus):
        shipright = _server(corpus, "shipright")

        result = canned_result(shipright, _tool(shipright, "track_shipment"), {"order_id": "A1"})

        record = result["record"]
        assert record["order_id"] == "A1"
        assert record["type"] == "shipment"
        assert {"id", "status", "updated_at", "due_date"} <= record.keys()
        assert result["summary"]

    def test_returns_several_records_for_list_shaped_tools(self, ledgerline):
        result = canned_result(ledgerline, _tool(ledgerline, "list_journal_entries"), {})

        assert len(result["items"]) == 3
        assert len({item["id"] for item in result["items"]}) == 3
        assert result["has_more"] is False

    @pytest.mark.parametrize(
        ("server_name", "tool_name"),
        [
            ("closeboard", "accrual_report"),
            ("contractvault", "find_contract"),
            ("filestore", "read_csv"),
            ("shipright", "late_deliveries"),
        ],
    )
    def test_treats_a_tool_described_as_a_list_as_list_shaped(self, corpus, server_name, tool_name):
        server = _server(corpus, server_name)

        result = canned_result(server, _tool(server, tool_name), {})

        assert "items" in result

    def test_confirms_a_write_with_a_reference_and_its_input(self, ledgerline):
        result = canned_result(ledgerline, _tool(ledgerline, "lock_period"), {"period": "2026-10"})

        assert result["status"] == "done"
        assert result["reference"].startswith("lock-")
        assert result["input"] == {"period": "2026-10"}
        assert "record" not in result

    def test_returns_a_page_of_text_about_the_url_on_a_docs_server(self, corpus):
        learn = _server(corpus, "microsoft-learn")
        url = "https://learn.microsoft.com/azure/azure-functions/functions-identity"

        result = canned_result(learn, _tool(learn, "microsoft_docs_fetch"), {"url": url})

        assert "functions identity" in result["content"]
        assert result["title"].startswith("Functions identity")
        assert "record" not in result

    def test_returns_several_pages_for_a_docs_search(self, corpus):
        aws = _server(corpus, "aws-knowledge")
        tool = _tool(aws, "aws___search_documentation")

        result = canned_result(aws, tool, {"search_phrase": "Bedrock regions", "limit": 5})

        assert len(result["results"]) == 3
        assert all("Bedrock regions" in page["content"] for page in result["results"])

    def test_keeps_records_for_servers_without_text_replies(self, ledgerline):
        assert ledgerline.reply == "records"

    def test_every_core_tool_gets_a_json_result(self, corpus):
        for server in corpus.servers:
            for tool in server.tools:
                result = canned_result(server, tool, {"id": "x"})

                assert json.loads(json.dumps(result))["ok"] is True


class TestServerOverMcp:
    @pytest.mark.asyncio
    async def test_lists_every_tool_with_its_corpus_schema(self, ledgerline, recorder):
        async with Client(build_server(ledgerline, recorder)) as client:
            listed = await client.list_tools()

        by_name = {tool.name: tool for tool in listed.tools}
        assert set(by_name) == {tool.name for tool in ledgerline.tools}
        assert by_name["post_adjustment"].input_schema["required"] == [
            "amount",
            "credit_account",
            "debit_account",
            "memo",
        ]
        assert by_name["post_adjustment"].annotations.read_only_hint is False

    @pytest.mark.asyncio
    async def test_records_a_call_and_returns_a_canned_result(self, ledgerline, recorder):
        async with Client(build_server(ledgerline, recorder)) as client:
            result = await client.call_tool("lock_period", {"period": "2026-10"})

        assert result.is_error is False
        assert result.structured_content["tool"] == "lock_period"
        assert _lines(recorder) == [
            {
                "arguments": {"period": "2026-10"},
                "known_tool": True,
                "server": "ledgerline",
                "timestamp": _lines(recorder)[0]["timestamp"],
                "tool": "lock_period",
            }
        ]

    @pytest.mark.asyncio
    async def test_records_and_rejects_an_unknown_tool(self, ledgerline, recorder):
        async with Client(build_server(ledgerline, recorder)) as client:
            result = await client.call_tool("refund_payment", {})

        assert result.is_error is True
        assert _lines(recorder)[0]["known_tool"] is False


class TestApp:
    def test_mounts_only_core_servers_unless_padding_is_asked_for(self, corpus, recorder):
        app = build_app(corpus, recorder, include_padding=False, allowed_hosts=[])

        mounted = {route.path for route in app.routes}
        assert mounted == {f"/{server.name}" for server in corpus.servers if not server.padding}

    @pytest.mark.asyncio
    async def test_answers_a_tool_call_over_streamable_http(self, corpus, recorder):
        app = build_app(corpus, recorder, include_padding=False, allowed_hosts=[])
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "get_stock_level", "arguments": {"sku": "SKU-1"}},
        }
        headers = {
            "accept": "application/json, text/event-stream",
            "mcp-protocol-version": "2025-06-18",
        }

        async with app.router.lifespan_context(app):
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(
                transport=transport, base_url="http://127.0.0.1:9100"
            ) as client:
                response = await client.post("/stockroom/mcp", json=request, headers=headers)

        assert response.status_code == 200, response.text
        assert _lines(recorder)[0]["tool"] == "get_stock_level"

    @pytest.mark.asyncio
    async def test_refuses_a_host_header_it_was_not_told_to_accept(self, corpus, recorder):
        app = build_app(corpus, recorder, include_padding=False, allowed_hosts=[])
        request = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        headers = {
            "accept": "application/json, text/event-stream",
            "mcp-protocol-version": "2025-06-18",
        }

        async with app.router.lifespan_context(app):
            transport = httpx2.ASGITransport(app=app)
            async with httpx2.AsyncClient(
                transport=transport, base_url="http://evil.example"
            ) as client:
                response = await client.post("/stockroom/mcp", json=request, headers=headers)

        assert response.status_code in (400, 403, 421)

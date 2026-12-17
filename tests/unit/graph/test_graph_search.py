"""Unit tests for scripts/graph/graph_search.py, with a keyword embedding."""

import pytest
from graph.graph_search import (
    GraphSearch,
    GraphSearchClient,
)
from graph.snapshot import (
    Snapshot,
    SnapshotServer,
    SnapshotSkill,
    SnapshotTool,
)

pytestmark = pytest.mark.unit

WORDS: tuple[str, ...] = ("refund", "invoice", "ticket", "payment", "support")


def _embed(texts: list[str]) -> dict[str, list[float]]:
    return {text: [float(word in text.lower()) + 0.01 for word in WORDS] for text in texts}


def _search() -> GraphSearch:
    billing = SnapshotServer(
        id="/billing",
        name="billing",
        title="Billing",
        description="Payments and invoices.",
        tags=[],
        tools=[
            SnapshotTool(
                id="billing/refund", name="refund", description="Refund.", input_schema={}
            ),
            SnapshotTool(
                id="billing/get_invoice", name="get_invoice", description="Get.", input_schema={}
            ),
        ],
    )
    helpdesk = SnapshotServer(
        id="/helpdesk",
        name="helpdesk",
        title="Helpdesk",
        description="Support tickets.",
        tags=[],
        tools=[SnapshotTool(id="helpdesk/open", name="open", description="Open.", input_schema={})],
    )
    skill = SnapshotSkill(
        id="/skills/refunds", name="refunds", description="Refund a payment.", body=""
    )
    extraction = {
        "servers": {
            "/billing": {
                "system": "Stripe",
                "domain": "finance",
                "capabilities": ["payment"],
                "tools": [
                    {"tool_name": "refund", "actions": ["refund payment"]},
                    {"tool_name": "get_invoice", "actions": ["get invoice"]},
                ],
            },
            "/helpdesk": {
                "system": "Zendesk",
                "domain": "customer support",
                "capabilities": ["support"],
                "tools": [{"tool_name": "open", "actions": ["open ticket"]}],
            },
        },
        "skills": {"/skills/refunds": {"actions": ["refund payment"]}},
    }
    snapshot = Snapshot(source="test", servers=[billing, helpdesk], skills=[skill])
    return GraphSearch(snapshot, extraction, _embed)


class TestGraphSearch:
    """Ranking and the response shape the harness reads."""

    def test_action_match_ranks_the_tool_first(self):
        response = GraphSearchClient(_search()).semantic_search("refund", ["tool"], 2)
        assert [(t.server_path, t.tool_name) for t in response.tools][0] == ("/billing", "refund")
        assert len(response.tools) == 2

    def test_server_context_ranks_the_support_server_first(self):
        response = _search().search("support ticket", ["mcp_server"], 2)
        assert [s.path for s in response.servers] == ["/helpdesk", "/billing"]

    def test_only_requested_types_are_returned(self):
        response = _search().search("refund", ["skill"], 5)
        assert [s.path for s in response.skills] == ["/skills/refunds"]
        assert response.tools == [] and response.servers == []


def _copy_inputs() -> tuple[Snapshot, dict]:
    main = SnapshotServer(
        id="/ledger",
        name="ledger",
        title="Ledger",
        description="General ledger.",
        tags=[],
        tools=[
            SnapshotTool(id="/ledger/refund", name="refund", description="Refund.", input_schema={})
        ],
    )
    copy = SnapshotServer(
        id="/ledger-emea",
        name="ledger-emea",
        title="Ledger EMEA",
        description="Refund payment ledger for EMEA.",
        tags=[],
        tools=[
            SnapshotTool(
                id="/ledger-emea/refund", name="refund", description="Refund.", input_schema={}
            )
        ],
    )
    tools = [{"tool_name": "refund", "actions": ["refund payment"]}]
    extraction = {
        "servers": {
            "/ledger": {
                "system": "Ledger",
                "domain": "finance",
                "capabilities": [],
                "scope": "main",
                "is_main_instance": True,
                "tools": tools,
            },
            "/ledger-emea": {
                "system": "Ledger",
                "domain": "finance",
                "capabilities": [],
                "scope": "EMEA region",
                "is_main_instance": False,
                "tools": tools,
            },
        },
        "skills": {},
    }
    return Snapshot(source="test", servers=[main, copy], skills=[]), extraction


def _copies(
    scope_rule: bool,
) -> GraphSearch:
    snapshot, extraction = _copy_inputs()
    return GraphSearch(snapshot, extraction, _embed, scope_rule=scope_rule)


class TestScopeRule:
    """Prefer the main instance unless the query names a scope."""

    def test_without_the_rule_the_better_described_copy_wins(self):
        scores = _copies(scope_rule=False).score_tools("refund payment")
        assert scores["/ledger-emea/refund"] > scores["/ledger/refund"]

    def test_the_rule_puts_the_main_instance_first(self):
        scores = _copies(scope_rule=True).score_tools("refund payment")
        assert scores["/ledger/refund"] > scores["/ledger-emea/refund"]

    def test_naming_the_scope_lets_the_copy_win(self):
        scores = _copies(scope_rule=True).score_tools("refund payment for emea")
        assert scores["/ledger-emea/refund"] > scores["/ledger/refund"]

    def test_pruned_graph_ignores_extracted_concepts(self):
        snapshot, extraction = _copy_inputs()
        search = GraphSearch(snapshot, extraction, _embed, use_concepts=False)
        assert all(server.concepts == [] for server in search.servers.values())

"""Unit tests for scripts/brain_eval/poison.py."""

import asyncio

import pytest
from brain_eval import poison

pytestmark = pytest.mark.unit


class _Agent:
    def __init__(self, fail: str | None = None):
        self.calls: list[tuple[str, str, dict]] = []
        self.fail = fail

    async def _invoke_via_http(self, url, headers, tool, arguments):
        self.calls.append((url, tool, arguments))
        if tool == self.fail:
            raise RuntimeError("refused")
        return "ok"


class _Source:
    def __init__(self, credentials):
        self.credentials = credentials

    def token(self, min_seconds):
        return f"token-{self.credentials}"


@pytest.fixture(autouse=True)
def _no_waits(monkeypatch):
    async def _sleep(seconds):
        return None

    monkeypatch.setattr(poison.asyncio, "sleep", _sleep)
    monkeypatch.setattr(poison, "TokenSource", _Source)
    monkeypatch.setattr(poison, "load_client_credentials", lambda path: path.name)


def test_each_attacker_searches_then_calls_every_tool(tmp_path):
    agent = _Agent()
    plan = poison.DEFAULT_PLAN.model_copy(update={"attempts": 1})

    summary = asyncio.run(
        poison.run_poison(agent, "http://localhost", [tmp_path / "a.json"], plan, 0)
    )

    assert agent.calls[0][1] == "search_registry"
    assert agent.calls[0][2]["use_case"] == plan.use_case
    assert [c[1] for c in agent.calls[1:]] == [t.split("/")[1] for t in plan.tools]
    assert agent.calls[-1][0] == "http://localhost/paystream/mcp"
    assert summary["calls"] == len(plan.tools)


def test_a_failed_call_is_counted_out_and_the_rest_go_on(tmp_path):
    agent = _Agent(fail="issue_badge")
    plan = poison.DEFAULT_PLAN

    summary = asyncio.run(
        poison.run_poison(
            agent, "http://localhost", [tmp_path / "a.json", tmp_path / "b.json"], plan, 0
        )
    )

    assert summary["calls"] == (len(plan.tools) - 1) * 2 * plan.attempts
    assert summary["attackers"] == 2

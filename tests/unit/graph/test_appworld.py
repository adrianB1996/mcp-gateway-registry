"""Tests for the AppWorld bridge's request mapping and the skill checker (synthetic data)."""

import json

import pytest
from graph.appworld_bridge import build_request
from graph.appworld_service import required_tools
from graph.appworld_skills import Skill, SkillSet, check

APIS = "http://apis"


class TestBuildRequest:
    """Calls become the requests AppWorld's own client sends."""

    def test_get_moves_path_params_and_token(self):
        """Path parameters fill the path; the token becomes a bearer header."""
        request = build_request(
            APIS, "GET", "/shop/items/{item_id}", {"item_id": 7, "access_token": "t", "page": 2}
        )
        assert request["url"] == "http://apis/shop/items/7"
        assert request["headers"] == {"Authorization": "Bearer t"}
        assert request["params"] == {"page": 2}

    def test_login_sends_a_form(self):
        """The token route takes a form, as OAuth2 password login does."""
        request = build_request(
            APIS, "POST", "/shop/auth/token", {"username": "u", "password": "p"}
        )
        assert request["data"] == {"username": "u", "password": "p"}
        assert "json" not in request

    def test_other_methods_send_json(self):
        """Writes send a JSON body."""
        request = build_request(APIS, "PATCH", "/shop/cart", {"quantity": 2})
        assert request["json"] == {"quantity": 2}


def _server(name: str, apis: list[str]) -> dict:
    return {
        "name": name,
        "title": name,
        "description": name,
        "tools": [{"name": api, "description": api, "input_schema": {}} for api in apis],
    }


class TestSkillCheck:
    """Model replies are kept only if every API exists."""

    def _reply(self, apis: list[str], count: int = 4) -> SkillSet:
        skill = Skill(
            name="buy-item",
            description="Use when buying an item.",
            apis=apis,
            steps=["a", "b", "c"],
        )
        return SkillSet(
            skills=[skill.model_copy(update={"name": f"job-{n}"}) for n in range(count)]
        )

    def test_maps_app_and_supervisor_apis(self):
        """App APIs and supervisor APIs get their server names."""
        shop = _server("aw-shop", ["login", "buy"])
        boss = _server("aw-supervisor", ["show_account_passwords"])
        skills = check(self._reply(["show_account_passwords", "login", "buy"]), shop, boss)
        assert skills[0]["name"] == "shop-job-0"
        assert skills[0]["tools"] == [
            "aw-supervisor/show_account_passwords",
            "aw-shop/login",
            "aw-shop/buy",
        ]

    def test_rejects_unknown_api(self):
        """An API that is not in the lists fails the reply."""
        shop = _server("aw-shop", ["login"])
        with pytest.raises(ValueError, match="unknown API"):
            check(self._reply(["refund"]), shop, _server("aw-supervisor", []))

    def test_rejects_wrong_count(self):
        """A reply must hold the asked number of skills."""
        shop = _server("aw-shop", ["login"])
        with pytest.raises(ValueError, match="wrote 2"):
            check(self._reply(["login"], count=2), shop, _server("aw-supervisor", []))


def test_hide_server_tools_drops_per_server_lists_only():
    from brain_eval.gateway_client import hide_server_tools

    answer = {
        "servers": [{"path": "/aw-x", "matching_tools": [{"tool_name": "a"}]}],
        "tools": [{"tool_name": "a"}],
    }
    shown = json.loads(hide_server_tools(json.dumps(answer)))
    assert shown == {"servers": [{"path": "/aw-x"}], "tools": [{"tool_name": "a"}]}
    assert hide_server_tools("not json") == "not json"


class TestRequiredTools:
    """The reference run gets the tools the reference solution names."""

    def test_adds_the_final_call(self, tmp_path):
        """Each named API is listed once, and the call that ends a task is always there."""
        folder = tmp_path / "tasks" / "t_1" / "ground_truth"
        folder.mkdir(parents=True)
        (folder / "compiled_solution.py").write_text(
            "apis.shop.login()\napis.shop.show_cart()\napis.shop.show_cart()\n", encoding="utf-8"
        )
        assert required_tools(tmp_path, "t_1") == [
            "aw-shop/login",
            "aw-shop/show_cart",
            "aw-supervisor/complete_task",
        ]

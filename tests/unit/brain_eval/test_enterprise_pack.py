"""Unit tests for the enterprise pack under tests/fixtures/brain_eval/enterprise."""

import json
from collections import Counter

import pytest
from brain_eval import build_corpus
from brain_eval.corpus import build_flows

pytestmark = pytest.mark.unit

ENTERPRISE_DIR = build_corpus.FIXTURE_DIR / "enterprise"
PERSONAS_FILE = ENTERPRISE_DIR / "personas.json"


@pytest.fixture(scope="module")
def corpus():
    return build_flows(
        build_corpus.load_domains(build_corpus.DOMAINS_DIR),
        build_corpus.load_domains(ENTERPRISE_DIR),
    )


@pytest.fixture(scope="module")
def personas() -> dict:
    return json.loads(PERSONAS_FILE.read_text(encoding="utf-8"))


def _goal_ids() -> set[str]:
    return {
        goal.id for domain in build_corpus.load_domains(ENTERPRISE_DIR) for goal in domain.goals
    }


def _users_per_goal(
    personas: dict,
) -> Counter:
    return Counter(goal for goals in personas["personas"].values() for goal in goals)


class TestEnterprisePack:
    """The pack builds with the core domains and its persona plan matches its goals."""

    def test_builds_with_core_domains(self, corpus):
        assert corpus.stats()["goals"] == len(_goal_ids())

    def test_expected_groups_cover_every_goal_once(self, personas):
        expected = personas["expected"]
        groups = [*expected["shared"], *expected["floor"], *expected["held_out"]]
        assert sorted(groups) == sorted(_goal_ids())

    def test_shared_goals_reach_the_minimum_users(self, personas):
        users = _users_per_goal(personas)
        assert all(users[goal] >= personas["min_users"] for goal in personas["expected"]["shared"])

    def test_floor_goals_stay_below_the_minimum_users(self, personas):
        users = _users_per_goal(personas)
        floor = personas["expected"]["floor"]
        assert all(1 <= users[goal] < personas["min_users"] for goal in floor)

    def test_held_out_goals_have_no_users(self, personas):
        users = _users_per_goal(personas)
        assert all(users[goal] == 0 for goal in personas["expected"]["held_out"])

    def test_precision_pairs_name_real_goals(self, personas):
        goals = _goal_ids()
        pairs = personas["precision_pairs"]
        assert set(pairs) <= goals
        assert set(pairs.values()) <= goals

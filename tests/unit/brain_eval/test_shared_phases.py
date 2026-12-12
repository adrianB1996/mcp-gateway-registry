"""Unit tests for scripts/brain_eval/shared_phases.py on the enterprise corpus."""

from collections import Counter

import pytest
from brain_eval import build_corpus
from brain_eval.fake_servers import load_corpus
from brain_eval.rounds import goal_unit, phrasing_number
from brain_eval.run_tasks import select_shared_phase
from brain_eval.shared_phases import (
    NEWCOMER,
    NEWCOMER_PHRASING,
    PersonaPlan,
    colleague_tasks,
    newcomer_tasks,
    users_per_goal,
)

pytestmark = pytest.mark.unit

PERSONAS_FILE = build_corpus.ENTERPRISE_DIR / "personas.json"


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(build_corpus.ENTERPRISE_FILE)


@pytest.fixture(scope="module")
def plan() -> PersonaPlan:
    return PersonaPlan.model_validate_json(PERSONAS_FILE.read_text(encoding="utf-8"))


class TestColleagueTasks:
    def test_one_task_per_persona_goal(self, corpus, plan):
        tasks, _ = colleague_tasks(corpus, plan)

        assert len(tasks) == sum(len(goals) for goals in plan.personas.values())

    def test_colleagues_on_one_goal_use_different_phrasings(self, corpus, plan):
        tasks, _ = colleague_tasks(corpus, plan)
        onboarding = [t for t in tasks if t.goal_id == "ent-contractor-onboard"]

        assert sorted(phrasing_number(t) for t in onboarding) == [1, 1, 2, 3]

    def test_each_persona_task_goes_to_that_persona_s_caller(self, corpus, plan):
        tasks, caller_of = colleague_tasks(corpus, plan)
        index = {persona: n for n, persona in enumerate(plan.personas)}

        assert all(caller_of[goal_unit(t)] == index[t.group] for t in tasks)

    def test_callers_take_turns(self, corpus, plan):
        tasks, caller_of = colleague_tasks(corpus, plan)
        first = [caller_of[goal_unit(t)] for t in tasks[: len(plan.personas)]]

        assert sorted(first) == list(range(len(plan.personas)))

    def test_never_uses_the_newcomer_phrasing(self, corpus, plan):
        tasks, _ = colleague_tasks(corpus, plan)

        assert all(phrasing_number(t) < NEWCOMER_PHRASING for t in tasks)

    def test_unknown_goal_is_an_error(self, corpus, plan):
        bad = plan.model_copy(update={"personas": {"x": ["no-such-goal"]}})

        with pytest.raises(ValueError, match="no-such-goal"):
            colleague_tasks(corpus, bad)


class TestNewcomerTasks:
    def test_every_goal_once_in_the_newcomer_phrasing(self, corpus, plan):
        tasks, caller_of = newcomer_tasks(corpus, plan)

        assert Counter(t.goal_id for t in tasks) == Counter({t.goal_id: 1 for t in tasks})
        assert len(tasks) == len({t.goal_id for t in corpus.tasks})
        assert all(phrasing_number(t) == NEWCOMER_PHRASING for t in tasks)
        assert set(caller_of.values()) == {len(plan.personas)}
        assert {t.group for t in tasks} == {NEWCOMER}


class TestSelection:
    def test_needs_a_caller_per_persona_and_the_newcomer(self, corpus):
        with pytest.raises(ValueError, match="needs 8"):
            select_shared_phase(corpus, "newcomer", PERSONAS_FILE, callers=3, gap_seconds=0)

    def test_returns_the_phase_s_tasks_and_a_schedule(self, corpus, plan):
        tasks, schedule = select_shared_phase(
            corpus, "colleagues", PERSONAS_FILE, callers=8, gap_seconds=0
        )

        assert len(tasks) == sum(users_per_goal(plan).values())
        assert schedule is not None

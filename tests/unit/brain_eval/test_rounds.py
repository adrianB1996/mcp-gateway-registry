"""Unit tests for scripts/brain_eval/rounds.py and the learning-curve parts of the runners."""

import json
from collections import Counter
from types import SimpleNamespace

import pytest
from brain_eval import build_corpus, rounds, run_tasks
from brain_eval.compare_runs import compare, format_comparison, learning_gain
from brain_eval.corpus import Task
from brain_eval.fake_servers import load_corpus
from brain_eval.task_runner import AgentRun, CallerSchedule, CallLog
from brain_eval.task_runner import run_tasks as run_all

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(build_corpus.CORPUS_FILE)


@pytest.fixture(scope="module")
def held_out(corpus):
    return rounds.held_out_goals(corpus)


def _task(task_id, goal_id, group=None, tools=1):
    return Task(
        id=task_id,
        goal_id=goal_id,
        domain="finance",
        text=task_id,
        expected_tools=[f"s/t{i}" for i in range(tools)],
        expected_skills=[],
        group=group,
        split="hidden",
        goal_seen_in_tuning=False,
    )


class TestUnitsAndPhrasings:
    def test_group_variants_are_separate_units(self):
        assert rounds.goal_unit(_task("refund-2-amer", "refund", "amer")) == "refund-amer"
        assert rounds.goal_unit(_task("close-1", "close")) == "close"

    def test_phrasing_comes_from_the_task_id(self):
        assert rounds.phrasing_number(_task("refund-2-amer", "refund", "amer")) == 2
        assert rounds.phrasing_number(_task("close-3", "close")) == 3

    def test_a_task_id_without_a_phrasing_is_refused(self):
        with pytest.raises(ValueError, match="phrasing"):
            rounds.phrasing_number(_task("close", "close"))


class TestHeldOutGoals:
    def test_holds_out_a_quarter_of_the_goals(self, corpus, held_out):
        goals = {task.goal_id for task in corpus.tasks}
        assert len(held_out) == (len(goals) + 3) // 4

    def test_is_spread_over_tool_counts(self, corpus, held_out):
        first = {}
        for task in corpus.tasks:
            first.setdefault(task.goal_id, task)
        held = Counter(len(first[g].expected_tools) for g in held_out)
        assert set(held) == {1, 2, 3}

    def test_is_the_same_every_time(self, corpus, held_out):
        assert rounds.held_out_goals(corpus) == held_out


class TestRoundTasks:
    def test_rounds_use_successive_phrasings_of_the_repeated_goals(self, corpus, held_out):
        first, second = (rounds.round_tasks(corpus, n, held_out) for n in (1, 2))
        assert [rounds.goal_unit(t) for t in first] == [rounds.goal_unit(t) for t in second]
        assert {rounds.phrasing_number(t) for t in first} == {1}
        assert {rounds.phrasing_number(t) for t in second} == {2}
        assert not {t.goal_id for t in first} & held_out

    def test_the_last_round_adds_the_held_out_goals(self, corpus, held_out):
        last = rounds.round_tasks(corpus, rounds.ROUNDS, held_out)
        first = rounds.round_tasks(corpus, 1, held_out)
        added = {t.goal_id for t in last} - {t.goal_id for t in first}
        assert added == held_out
        assert {rounds.phrasing_number(t) for t in last} == {rounds.ROUNDS}

    def test_every_keeps_the_same_units_in_each_round(self, corpus, held_out):
        first, second = (rounds.round_tasks(corpus, n, held_out, every=5) for n in (1, 2))
        assert 0 < len(first) < 20
        assert [rounds.goal_unit(t) for t in first] == [rounds.goal_unit(t) for t in second]

    @pytest.mark.parametrize("number", [0, rounds.ROUNDS + 1])
    def test_a_round_out_of_range_is_refused(self, corpus, held_out, number):
        with pytest.raises(ValueError, match="round"):
            rounds.round_tasks(corpus, number, held_out)


class TestCallers:
    def test_group_variants_go_to_different_callers(self):
        tasks = [_task("r-1-amer", "r", "amer"), _task("r-1-emea", "r", "emea")]
        assert rounds.assign_callers(tasks, 3) == {"r-amer": 0, "r-emea": 1}

    def test_other_units_balance_the_callers(self, corpus, held_out):
        every_round = [t for n in (1, 2, 3) for t in rounds.round_tasks(corpus, n, held_out)]
        load = Counter(rounds.assign_callers(every_round, 3).values())
        assert max(load.values()) - min(load.values()) <= 1

    def test_interleave_takes_turns_and_keeps_each_callers_order(self):
        tasks = [_task(f"g{i}-1", f"g{i}") for i in range(5)]
        caller_of = {"g0": 0, "g1": 0, "g2": 1, "g3": 1, "g4": 0}
        ordered = rounds.interleave(tasks, caller_of)
        assert [t.goal_id for t in ordered] == ["g0", "g2", "g1", "g3", "g4"]

    def test_fewer_than_one_caller_is_refused(self):
        with pytest.raises(ValueError, match="callers"):
            rounds.assign_callers([], 0)


class TestCallerSchedule:
    async def test_a_caller_waits_only_until_its_gap_has_passed(self):
        clock = SimpleNamespace(now=100.0)
        waits = []

        async def sleep(seconds):
            waits.append(seconds)
            clock.now += seconds

        schedule = CallerSchedule({"a": 0, "b": 1}, 35.0, lambda: clock.now, sleep)
        a, b = _task("a-1", "a"), _task("b-1", "b")

        assert await schedule.start(a) == 0
        schedule.finish(0)
        clock.now += 10
        assert await schedule.start(b) == 1
        schedule.finish(1)
        clock.now += 10
        await schedule.start(a)

        assert waits == [pytest.approx(15.0)]
        assert schedule.current == 0

    async def test_run_tasks_records_round_caller_and_held_out(self, tmp_path):
        tasks = [_task("a-1", "a"), _task("b-1", "b")]
        schedule = CallerSchedule({"a": 0, "b": 1}, 0.0)
        seen = []

        async def agent(text):
            seen.append(schedule.current)
            return AgentRun()

        results = await run_all(
            tasks,
            agent,
            CallLog(tmp_path / "c.jsonl"),
            schedule=schedule,
            round_number=3,
            held_out=frozenset({"b"}),
        )

        assert seen == [0, 1]
        assert [(r.round, r.caller, r.held_out, r.unit) for r in results] == [
            (3, 0, False, "a"),
            (3, 1, True, "b"),
        ]


def _search_result(tools):
    entry = {
        "scope": "you",
        "tools": [{"route": f"/{t.split('/')[0]}", "tool": t.split("/")[1]} for t in tools],
    }
    return json.dumps({"tools": [], "worked_before": [entry], "search_id": "x"})


class TestSearchDetails:
    def test_records_what_a_search_added_and_whether_it_was_used(self):
        messages = [
            SimpleNamespace(type="human", content="close the books"),
            SimpleNamespace(
                type="ai",
                content="",
                tool_calls=[{"id": "c1", "name": "search_registry", "args": {"query": "close"}}],
                usage_metadata={"input_tokens": 3000},
            ),
            SimpleNamespace(
                type="tool",
                name="search_registry",
                tool_call_id="c1",
                content=_search_result(
                    ["ledgerline/trial_balance", "closeboard/reconcile_account"]
                ),
            ),
            SimpleNamespace(
                type="ai",
                content="",
                tool_calls=[
                    {
                        "id": "c2",
                        "name": "invoke_mcp_tool",
                        "args": {"server_name": "/ledgerline", "tool_name": "trial_balance"},
                    }
                ],
                usage_metadata={"input_tokens": 7000},
            ),
            SimpleNamespace(type="ai", content="Done.", tool_calls=[]),
        ]
        stamps = [0.0, 1.0, 1.25, 4.0, 6.0]

        run = run_tasks.agent_run_from_messages(messages, stamps)

        [detail] = run.search_details
        assert detail.query == "close"
        assert detail.added == ["ledgerline/trial_balance", "closeboard/reconcile_account"]
        assert detail.added_used is True
        assert detail.latency_seconds == pytest.approx(0.25)
        assert (run.prompt_tokens, run.max_prompt_tokens) == (10000, 7000)

    def test_an_addition_called_before_the_search_does_not_count_as_used(self):
        messages = [
            SimpleNamespace(
                type="ai",
                content="",
                tool_calls=[
                    {
                        "id": "c0",
                        "name": "invoke_mcp_tool",
                        "args": {"server_name": "s", "tool_name": "t"},
                    },
                    {"id": "c1", "name": "search_registry", "args": {"query": "q"}},
                ],
            ),
            SimpleNamespace(
                type="tool",
                name="search_registry",
                tool_call_id="c1",
                content=_search_result(["s/t"]),
            ),
        ]

        [detail] = run_tasks.agent_run_from_messages(messages).search_details

        assert detail.added == ["s/t"] and detail.added_used is False
        assert detail.latency_seconds is None

    @pytest.mark.parametrize(
        "content",
        [
            "Error calling search_registry: boom",
            json.dumps({"tools": []}),
            [{"type": "text", "text": json.dumps({"worked_before": []})}],
            "[1, 2]",
        ],
    )
    def test_results_with_nothing_added_give_no_tools(self, content):
        assert run_tasks.added_tools(content) == []

    def test_content_blocks_and_leading_text_are_read(self):
        blocks = [{"type": "text", "text": "Result: " + _search_result(["s/t"])}]
        assert run_tasks.added_tools(blocks) == ["s/t"]


def _round_task(unit, number, completed, held=False, run=0):
    return {
        "task_id": f"{unit}-{number}",
        "run": run,
        "completed": completed,
        "expected_tools": ["s/a"],
        "split": "hidden",
        "round": number,
        "held_out": held,
        "unit": unit,
    }


def _report(tasks):
    return {
        "overall": {},
        "tasks": tasks,
        "model": "m",
        "model_digest": "d",
        "corpus_sha256": "c",
        "system_prompt": "p",
    }


class TestLearningComparison:
    def test_rounds_are_slices_and_the_gain_growth_is_paired_by_goal(self):
        base = _report(
            [_round_task(u, n, 0.0) for u in ("g1", "g2") for n in (1, 2, 3)]
            + [_round_task("h", 3, 0.0, held=True)]
        )
        learner = _report(
            [_round_task(u, 1, 0.0) for u in ("g1", "g2")]
            + [_round_task(u, 2, 0.0) for u in ("g1", "g2")]
            + [_round_task("g1", 3, 1.0), _round_task("g2", 3, 0.0)]
            + [_round_task("h", 3, 0.0, held=True)]
        )

        result = compare(base, learner)

        names = [item.name for item in result.slices["round"]]
        assert names == [
            "round 1, repeated",
            "round 2, repeated",
            "round 3, held-out",
            "round 3, repeated",
        ]
        assert "split" not in result.slices
        assert result.learning.name == "gain, round 3 minus round 1"
        assert (result.learning.n, result.learning.difference) == (2, 0.5)
        assert result.learning.wins_b == 1
        assert "learning, repeated goals" in format_comparison(result)

    def test_runs_without_rounds_have_no_learning_line(self):
        plain = _report(
            [{"task_id": "t", "run": 0, "completed": 1.0, "expected_tools": [], "split": "hidden"}]
        )
        assert learning_gain(plain, plain) is None
        assert compare(plain, plain).learning is None


class TestRoundMeasures:
    def test_summarises_each_round_with_held_out_goals_apart(self):
        task = {
            "completed": 1.0,
            "clean_completed": 1.0,
            "steps": 4,
            "searches": ["q"],
            "called": ["s/a", "s/b"],
            "extra_calls": 1,
            "unknown_calls": 0,
            "unrequested_writes": [],
            "elapsed_seconds": 12.0,
            "max_prompt_tokens": 9000,
            "search_details": [{"added": ["s/a"], "added_used": True, "latency_seconds": 0.2}],
        }
        tasks = [
            {**task, "round": 1, "held_out": False},
            {
                **task,
                "round": 1,
                "held_out": False,
                "completed": 0.0,
                "search_details": [{"added": []}],
            },
            {**task, "round": 3, "held_out": True},
            {**task, "round": None},
        ]

        measures = rounds.round_measures(tasks)

        assert list(measures) == ["round 1, repeated", "round 3, held-out"]
        first = measures["round 1, repeated"]
        assert first["completion"] == 0.5
        assert first["steps_per_completed"] == 4.0
        assert first["searches_with_additions"] == 0.5
        assert first["additions_used"] == 1.0
        assert first["median_search_seconds"] == 0.2

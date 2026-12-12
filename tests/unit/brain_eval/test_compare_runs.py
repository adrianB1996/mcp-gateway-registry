"""Unit tests for scripts/brain_eval/compare_runs.py."""

import pytest
from brain_eval.compare_runs import CompareError, compare, format_comparison, report_kind

pytestmark = pytest.mark.unit


def _task(task_id, completed, tools=1, split="hidden", run=0):
    return {
        "task_id": task_id,
        "run": run,
        "completed": completed,
        "expected_tools": [f"s/t{i}" for i in range(tools)],
        "split": split,
    }


def _tasks_report(tasks, model="m", digest="d", sha="c", prompt="p"):
    return {
        "overall": {},
        "tasks": tasks,
        "model": model,
        "model_digest": digest,
        "corpus_sha256": sha,
        "system_prompt": prompt,
    }


def _retrieval_report(scores, sha="c"):
    return {
        "categories": {},
        "corpus_sha256": sha,
        "items": [
            {
                "id": item_id,
                "category": category,
                "scores": {"ndcg": ndcg, "recall": ndcg, "reciprocal_rank": ndcg, "hit_at_1": ndcg},
            }
            for item_id, category, ndcg in scores
        ],
    }


class TestReportKind:
    def test_recognises_both_kinds(self):
        assert report_kind(_tasks_report([])) == "tasks"
        assert report_kind(_retrieval_report([])) == "retrieval"

    def test_refuses_other_json(self):
        with pytest.raises(CompareError, match="Not a"):
            report_kind({"hello": 1})


class TestCompareTasks:
    def test_pairs_tasks_and_counts_wins(self):
        a = _tasks_report([_task("t1", 0), _task("t2", 1), _task("t3", 0)])
        b = _tasks_report([_task("t1", 1), _task("t2", 1), _task("t3", 1)])

        result = compare(a, b)

        assert result.overall.n == 3
        assert result.overall.difference == pytest.approx(2 / 3, abs=1e-4)
        assert (result.overall.wins_b, result.overall.wins_a) == (2, 0)
        assert result.warnings == []

    def test_needed_tools_scores_the_share_of_expected_tools_called(self):
        a_task = {**_task("t1", 0, tools=4), "called": ["s/t0", "x/other"]}
        b_task = {**_task("t1", 0, tools=4), "called": ["s/t0", "s/t1", "s/t2", "s/t2"]}
        empty = {**_task("t2", 0, tools=0), "called": []}

        result = compare(
            _tasks_report([a_task, empty]), _tasks_report([b_task, empty]), "needed_tools"
        )

        assert (result.overall.mean_a, result.overall.mean_b) == (
            pytest.approx(0.625),
            pytest.approx(0.875),
        )
        assert (result.overall.wins_b, result.overall.wins_a) == (1, 0)

    def test_repeats_are_averaged_per_task(self):
        a = _tasks_report([_task("t1", 0)])
        b = _tasks_report([_task("t1", 1, run=0), _task("t1", 0, run=1)])

        assert compare(a, b).overall.mean_b == 0.5

    def test_slices_by_expected_tool_count_and_split(self):
        a = _tasks_report([_task("t1", 0, tools=1), _task("t2", 0, tools=2, split="tuning")])
        b = _tasks_report([_task("t1", 1, tools=1), _task("t2", 0, tools=2, split="tuning")])

        result = compare(a, b)

        by_tools = {item.name: item for item in result.slices["expected tools"]}
        assert by_tools["1"].difference == 1.0
        assert by_tools["2"].difference == 0.0
        assert {item.name for item in result.slices["split"]} == {"hidden", "tuning"}

    def test_only_shared_tasks_are_paired(self):
        a = _tasks_report([_task("t1", 0), _task("t2", 1)])
        b = _tasks_report([_task("t1", 1), _task("t9", 1)])

        result = compare(a, b)

        assert (result.overall.n, result.only_in_a, result.only_in_b) == (1, 1, 1)

    def test_warns_when_the_models_differ(self):
        a = _tasks_report([_task("t1", 0)], model="qwen3:8b")
        b = _tasks_report([_task("t1", 1)], model="nemotron")

        assert any("different models" in warning for warning in compare(a, b).warnings)

    def test_no_shared_tasks_is_an_error(self):
        with pytest.raises(CompareError, match="share no items"):
            compare(_tasks_report([_task("t1", 0)]), _tasks_report([_task("t2", 0)]))


class TestCompareRetrieval:
    def test_defaults_to_ndcg_and_slices_by_category(self):
        a = _retrieval_report([("l1", "tool-name", 0.5), ("l2", "skill", 1.0)])
        b = _retrieval_report([("l1", "tool-name", 1.0), ("l2", "skill", 1.0)])

        result = compare(a, b)

        assert result.metric == "ndcg"
        assert result.overall.difference == 0.25
        assert {item.name for item in result.slices["category"]} == {"skill", "tool-name"}

    def test_task_metric_on_retrieval_is_refused(self):
        report = _retrieval_report([("l1", "skill", 1.0)])

        with pytest.raises(CompareError, match="does not apply"):
            compare(report, report, metric="completed")

    def test_mixed_kinds_are_refused(self):
        with pytest.raises(CompareError, match="One report"):
            compare(_tasks_report([_task("t1", 0)]), _retrieval_report([("t1", "skill", 1.0)]))


def test_table_shows_warnings_and_every_slice():
    a = _tasks_report([_task("t1", 0)], model="x")
    b = _tasks_report([_task("t1", 1)], model="y")

    text = format_comparison(compare(a, b, label_a="base", label_b="new"))

    assert "WARNING: The runs used different models" in text
    assert "expected tools:" in text
    assert "B = new, A = base" in text


@pytest.mark.parametrize("name", ["report.json", "retrieval.json", "tasks.json"])
def test_reports_in_a_run_folder_are_named_by_the_folder(name):
    from pathlib import Path

    from brain_eval.compare_runs import run_label

    assert run_label(Path("runs") / "2026-11-29-arm-a" / name) == "2026-11-29-arm-a"
    assert run_label(Path("candidate.json")) == "candidate"


class TestSeveralRuns:
    def test_merged_runs_score_each_task_by_its_mean(self):
        from brain_eval.compare_runs import merge_task_reports

        first = _tasks_report([_task("t1", 1.0), _task("t2", 0.0)])
        second = _tasks_report([_task("t1", 0.0), _task("t2", 0.0)])
        baseline = _tasks_report([_task("t1", 0.0), _task("t2", 0.0)])

        result = compare(baseline, merge_task_reports([first, second]))

        assert result.overall.mean_b == 0.25
        assert result.overall.wins_b == 1

    def test_refuses_to_merge_retrieval_reports(self):
        from brain_eval.compare_runs import merge_task_reports

        with pytest.raises(CompareError, match="whole-task"):
            merge_task_reports([_retrieval_report([("q1", "skill", 1.0)])])

    def test_slices_hidden_tasks_by_whether_their_goal_was_seen(self):
        seen = {**_task("t1", 1.0, tools=2), "goal_seen_in_tuning": True}
        unseen = {**_task("t2", 0.0), "goal_seen_in_tuning": False}
        report = _tasks_report([seen, unseen])

        result = compare(report, report)

        assert [item.name for item in result.slices["goal"]] == [
            "hidden, seen goal",
            "hidden, unseen goal",
        ]
        assert [item.name for item in result.slices["seen goal"]] == [
            "hidden, seen goal, multi-step"
        ]

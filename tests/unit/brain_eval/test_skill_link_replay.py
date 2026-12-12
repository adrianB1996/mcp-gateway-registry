"""Tests for the replay of links from skills to tools."""

import json

import pytest
from brain_eval import skill_link_replay as replay

pytestmark = pytest.mark.unit


def _task(
    run,
    read=(),
    called=(),
    task_id="t1",
    expected_skills=("s",),
    missing=(),
    expected=(),
    completed=False,
):
    return replay.TaskRun(
        run=run,
        corpus="c",
        task_id=task_id,
        expected_skills=list(expected_skills),
        skills_read=list(read),
        called=list(called),
        missing=list(missing),
        expected=list(expected),
        completed=completed,
    )


def _corpus(name, task_ids):
    return replay.Corpus(
        name=name,
        task_skills={task_id: ["s"] for task_id in task_ids},
        declared={"s": {"a/x", "a/z"}},
        descriptions={"s": "Do the thing."},
        bodies={"s": "# S\n1. Do the first thing.\n"},
    )


class TestPieces:
    def test_numbered_steps_become_sentences_and_clauses_without_the_heading(self):
        body = "# Close\n1. Reconcile every bank account.\n2. Run a trial balance, then lock the period.\n"

        assert replay.pieces(body) == [
            ("sentence", "Reconcile every bank account"),
            ("sentence", "Run a trial balance, then lock the period"),
            ("clause", "Reconcile every bank account"),
            ("clause", "Run a trial balance"),
            ("clause", "lock the period"),
        ]

    def test_pieces_under_three_words_are_dropped(self):
        assert replay.pieces("List cases. Reply.") == []


class TestLearnedLinks:
    def test_a_tool_needs_enough_other_runs_and_the_skipped_run_does_not_count(self):
        runs = [_task(f"r{n}", read=["s"], called=["a/x"]) for n in (1, 2, 3)]
        runs += [_task("r1", read=["s"], called=["b/y"]), _task("r2", read=["s"], called=["b/y"])]
        runs.append(_task("r4", read=["s"], called=["c/z"]))

        links = replay.learned_links(runs, "c", skip_run="r4")

        assert links["s"] == {"a/x"}

    def test_a_tool_called_more_often_without_the_skill_is_dropped(self):
        runs = [_task("r1", read=["s"], called=["a/x", "mail/send"])]
        runs.append(_task("r2", read=["s"], called=["a/x", "mail/send"]))
        runs.append(_task("r3", read=["s"], called=["a/x"]))
        runs += [_task(f"r{n % 3 + 1}", called=["mail/send"]) for n in range(9)]

        links = replay.learned_links(runs, "c", skip_run="", min_users=1)

        assert links["s"] == {"a/x"}


class TestSearchLinks:
    def test_the_top_backend_tools_of_the_chosen_split_are_linked(self):
        step_map = {
            "s": [
                replay.Piece(
                    split="clause",
                    text="lock the period",
                    alone=["a/x", "b/y"],
                    with_skill=["airegistry-tools/list_skills", "c/z", "d/w"],
                ),
                replay.Piece(split="sentence", text="whole", alone=["e/v"], with_skill=["e/v"]),
            ]
        }

        assert replay.search_links(step_map, "clause", "alone", top=1) == {"s": {"a/x"}}
        assert replay.search_links(step_map, "clause", "with_skill", top=1) == {"s": {"c/z"}}
        assert replay.search_links(step_map, "clause", "with_skill", top=2) == {"s": {"c/z", "d/w"}}


class TestScoreOffer:
    def test_missed_tools_listed_and_wrong_tools_are_counted_by_skill_read(self):
        runs = [
            _task("r1", read=["s"], missing=["a/y"], expected=["a/x", "a/y"]),
            _task("r2", missing=["a/x", "a/y"], expected=["a/x", "a/y"]),
            _task("r3", expected_skills=(), missing=["a/x"], expected=["a/x"]),
        ]
        offers = {"r1": {"a/y", "b/z"}, "r2": {"a/x"}, "r3": {"a/x"}}

        scored = replay.score_offer(runs, "c", lambda task: offers[task.run])

        assert scored["read"] == {
            "tasks": 1,
            "missed": 1,
            "missed_listed": 1.0,
            "wrong_per_task": 1.0,
        }
        assert scored["not_read"] == {
            "tasks": 1,
            "missed": 2,
            "missed_listed": 0.5,
            "wrong_per_task": 0.0,
        }


class TestLinkQuality:
    def test_precision_and_recall_against_the_declared_tools(self):
        quality = replay.link_quality({"s": {"a/x", "b/y"}}, {"s": {"a/x", "a/z"}, "t": {"c/w"}})

        assert quality == {"links": 2, "precision": 0.5, "recall": 0.333}


class TestLoadRuns:
    def test_the_corpus_is_detected_and_reports_without_skill_reads_are_skipped(self, tmp_path):
        task = {
            "task_id": "flow-1",
            "skills_read": ["/skills/s"],
            "called": ["a/x"],
            "missing": [],
            "expected_tools": ["a/x"],
            "completed": True,
        }
        (tmp_path / "run-a").mkdir()
        (tmp_path / "run-a" / "tasks.json").write_text(json.dumps({"tasks": [task]}))
        old = {key: value for key, value in task.items() if key != "skills_read"}
        (tmp_path / "run-b").mkdir()
        (tmp_path / "run-b" / "tasks.json").write_text(json.dumps({"tasks": [old]}))
        corpora = [_corpus("core", ["core-1"]), _corpus("flows", ["flow-1"])]

        runs = replay.load_runs(
            [tmp_path / "run-a" / "tasks.json", tmp_path / "run-b" / "tasks.json"], corpora
        )

        assert [(r.run, r.corpus, r.skills_read, r.completed) for r in runs] == [
            ("run-a", "flows", ["s"], True)
        ]


class TestReadingEffect:
    def test_completion_is_compared_within_the_same_task(self):
        runs = [
            _task("r1", read=["s"], completed=True, missing=[]),
            _task("r2", completed=False, missing=["a/z"]),
            _task("r3", task_id="t2", completed=True),
        ]

        effect = replay.reading_effect(runs, _corpus("c", ["t1", "t2"]))

        assert effect["tasks_both_ways"] == 1
        assert effect["within_task_difference"] == 1.0
        assert effect["within_task_better"] == 1
        assert effect["missed_in_declared"] == 1.0

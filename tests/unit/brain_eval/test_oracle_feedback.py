"""Tests for the ceiling test's perfect outcome feedback."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from brain_eval import oracle_feedback, run_baseline

from tests.unit.brain_eval.test_run_baseline import _args

START = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)


def _task(task_id, clean, caller=0, started=START, seconds=10):
    return {
        "task_id": task_id,
        "clean_completed": clean,
        "caller": caller,
        "started_at": started.isoformat(),
        "finished_at": (started + timedelta(seconds=seconds)).isoformat(),
    }


class _Collection:
    """Records update_many calls and reports a fixed count per call."""

    def __init__(self, modified):
        self.modified = modified
        self.calls = []

    def update_many(self, query, update):
        self.calls.append((query, update))
        return SimpleNamespace(modified_count=self.modified)


class TestFailedWindows:
    def test_only_wrong_tasks_get_a_window(self):
        tasks = [_task("right", 1.0), _task("wrong", 0.0, caller=1)]

        windows = oracle_feedback.failed_windows(tasks, ["c0", "c1"])

        assert [(w.task_id, w.caller) for w in windows] == [("wrong", "c1")]

    def test_window_is_widened_by_the_margin(self):
        windows = oracle_feedback.failed_windows([_task("wrong", 0.0)], ["c0"], margin_seconds=2.0)

        assert windows[0].start == START - timedelta(seconds=2)
        assert windows[0].end == START + timedelta(seconds=12)

    def test_task_without_times_is_refused(self):
        task = _task("old", 0.0)
        task["started_at"] = None

        with pytest.raises(ValueError, match="no caller or times"):
            oracle_feedback.failed_windows([task], ["c0"])

    def test_other_metric_can_decide(self):
        task = _task("wrong-but-complete", 0.0)
        task["completed"] = 1.0

        assert oracle_feedback.failed_windows([task], ["c0"], metric="completed") == []


class TestMarkFailed:
    def test_marks_only_succeeded_searches_of_the_caller_inside_the_window(self):
        windows = oracle_feedback.failed_windows([_task("wrong", 0.0)], ["c0"])
        collection = _Collection(modified=2)

        marked = oracle_feedback.mark_failed(collection, windows)

        query, update = collection.calls[0]
        assert marked == 2
        assert query["caller"] == "c0"
        assert query["outcome"] == "succeeded"
        assert query["created_at"]["$gte"] == windows[0].start
        assert update == {"$set": {"outcome": "failed"}}

    def test_no_windows_touch_nothing(self):
        collection = _Collection(modified=5)

        assert oracle_feedback.mark_failed(collection, []) == 0
        assert collection.calls == []


class TestSettings:
    def test_caller_name_is_the_service_account(self):
        assert oracle_feedback.caller_name("eval-caller-1") == "service-account-eval-caller-1"

    def test_connection_string_wins(self, monkeypatch):
        monkeypatch.setenv("MONGODB_CONNECTION_STRING", "mongodb://given")

        assert oracle_feedback.mongo_uri() == "mongodb://given"

    def test_uri_built_for_localhost_with_quoted_password(self, monkeypatch):
        monkeypatch.delenv("MONGODB_CONNECTION_STRING", raising=False)
        monkeypatch.setenv("DOCUMENTDB_USERNAME", "admin")
        monkeypatch.setenv("DOCUMENTDB_PASSWORD", "p@ss/word")
        monkeypatch.delenv("DOCUMENTDB_PORT", raising=False)

        uri = oracle_feedback.mongo_uri()

        assert uri.startswith("mongodb://admin:p%40ss%2Fword@localhost:27017/")

    def test_missing_credentials_are_refused(self, monkeypatch):
        for name in ("MONGODB_CONNECTION_STRING", "DOCUMENTDB_USERNAME", "DOCUMENTDB_PASSWORD"):
            monkeypatch.delenv(name, raising=False)

        with pytest.raises(ValueError, match="needs MONGODB_CONNECTION_STRING"):
            oracle_feedback.mongo_uri()

    def test_collection_name_carries_the_namespace(self, monkeypatch):
        monkeypatch.setenv("DOCUMENTDB_NAMESPACE", "eval")

        assert oracle_feedback.searches_collection_name() == "brain_searches_eval"


class TestRunBaselineOption:
    def _callers(self, tmp_path):
        paths = [tmp_path / f"eval-caller-{n}.json" for n in (1, 2, 3)]
        for path in paths:
            path.write_text("{}")
        return paths

    def test_oracle_feedback_needs_memory(self, tmp_path):
        args = _args(
            tmp_path,
            rounds=True,
            memory=False,
            oracle_feedback=True,
            callers=self._callers(tmp_path),
        )

        with pytest.raises(run_baseline.BaselineError, match="needs --rounds and --memory"):
            run_baseline._validate(args)

    def test_oracle_feedback_needs_database_credentials(self, tmp_path, monkeypatch):
        for name in ("MONGODB_CONNECTION_STRING", "DOCUMENTDB_USERNAME", "DOCUMENTDB_PASSWORD"):
            monkeypatch.delenv(name, raising=False)
        args = _args(
            tmp_path,
            rounds=True,
            memory=True,
            oracle_feedback=True,
            callers=self._callers(tmp_path),
        )

        with pytest.raises(run_baseline.BaselineError, match="Oracle feedback needs"):
            run_baseline._validate(args)

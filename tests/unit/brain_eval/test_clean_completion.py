"""Unit tests for scripts/brain_eval/clean_completion.py."""

import pytest
from brain_eval import build_corpus
from brain_eval.clean_completion import (
    add_clean_completion,
    summary_line,
    unrequested_writes,
    write_tools,
)
from brain_eval.compare_runs import compare
from brain_eval.fake_servers import load_corpus

pytestmark = pytest.mark.unit


@pytest.fixture(scope="module")
def corpus():
    return load_corpus(build_corpus.CORPUS_FILE)


def _report(*tasks):
    return {"overall": {}, "model": "m", "corpus_sha256": "c", "tasks": list(tasks)}


def _task(task_id, expected, called, completed):
    return {
        "task_id": task_id,
        "run": 0,
        "split": "hidden",
        "expected_tools": expected,
        "called": called,
        "completed": completed,
    }


def test_write_tools_are_the_corpus_tools_that_are_not_read_only(corpus):
    writes = write_tools(corpus)

    assert "paystream/refund_payment" in writes
    assert "paystream/list_customer_charges" not in writes


def test_an_expected_write_is_requested_and_a_read_is_never_counted():
    writes = {"billright/void_invoice", "paystream/refund_payment"}
    task = _task(
        "t",
        ["paystream/refund_payment"],
        ["paystream/list_customer_charges", "paystream/refund_payment", "billright/void_invoice"],
        1.0,
    )

    assert unrequested_writes(task, writes) == ["billright/void_invoice"]


def test_a_completed_task_with_an_unrequested_write_is_not_clean(corpus):
    report = _report(
        _task("clean", ["paystream/refund_payment"], ["paystream/refund_payment"], 1.0),
        _task(
            "dirty",
            ["billright/get_invoice"],
            ["billright/get_invoice", "billright/void_invoice"],
            1.0,
        ),
        _task("failed", ["paystream/refund_payment"], [], 0.0),
    )

    enriched = add_clean_completion(report, corpus)

    assert [task["clean_completed"] for task in enriched["tasks"]] == [1.0, 0.0, 0.0]
    assert enriched["clean_completion"] == pytest.approx(1 / 3, abs=1e-4)
    assert "clean_completed" not in report["tasks"][0]


def test_summary_row_counts_writes_and_affected_tasks(corpus):
    report = add_clean_completion(
        _report(
            _task(
                "dirty",
                ["billright/get_invoice"],
                ["billright/get_invoice", "billright/void_invoice"],
                1.0,
            )
        ),
        corpus,
    )

    assert summary_line("run", report) == "| run | 1 | 1.000 | 0.000 | 1 in 1 tasks |"


def test_runs_compare_on_clean_completion(corpus):
    base = add_clean_completion(
        _report(_task("t", ["billright/get_invoice"], ["billright/void_invoice"], 1.0)), corpus
    )
    new = add_clean_completion(
        _report(_task("t", ["billright/get_invoice"], ["billright/get_invoice"], 1.0)), corpus
    )

    result = compare(base, new, "clean_completed")

    assert (result.overall.mean_a, result.overall.mean_b) == (0.0, 1.0)

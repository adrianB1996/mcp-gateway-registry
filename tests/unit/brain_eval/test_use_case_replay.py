"""Tests for the use-case key replay."""

import pytest
from brain_eval import use_case_replay as replay


def _task(task_id, round_number, caller, text, searches, called, expected, clean=1.0, held=False):
    return {
        "task_id": task_id,
        "round": round_number,
        "caller": caller,
        "text": text,
        "searches": searches,
        "called": called,
        "expected_tools": expected,
        "missing": [tool for tool in expected if tool not in called],
        "clean_completed": clean,
        "held_out": held,
    }


def _similarity(texts):
    # Two-dimensional vectors: "refund" texts point one way, the rest the other.
    vectors = {t: ([1.0, 0.0] if "refund" in t.lower() else [0.0, 1.0]) for t in texts}
    return replay.Similarity(vectors, texts)


class TestTokensAndCosine:
    def test_tokens_keep_ids_and_drop_stopwords(self):
        assert replay.tokens("Refund the charge for C-2291.") == ["refund", "charge", "c-2291"]

    def test_dense_and_sparse_cosine(self):
        assert replay.cosine([1.0, 0.0], [1.0, 0.0]) == pytest.approx(1.0)
        assert replay.cosine({"a": 1.0}, {"b": 1.0}) == 0.0
        assert replay.cosine([0.0, 0.0], [1.0, 0.0]) == 0.0


class TestSimilarity:
    def test_hybrid_is_the_mean_of_semantic_and_lexical(self):
        texts = ["refund duplicate charge", "refund late fee"]
        similarity = _similarity(texts)

        semantic = similarity.score("semantic", *texts)
        lexical = similarity.score("lexical", *texts)

        assert semantic == pytest.approx(1.0)
        assert 0.0 < lexical < 1.0
        assert similarity.score("hybrid", *texts) == pytest.approx((semantic + lexical) / 2)


class TestRecall:
    def test_only_matching_past_tasks_give_tools(self):
        past = [
            replay.PastTask(keys=["refund a charge"], tools=["pay/refund"], clean=True),
            replay.PastTask(keys=["list devices"], tools=["it/devices"], clean=True),
        ]
        similarity = _similarity(["refund a charge", "list devices", "refund this"])

        added = replay.recall(["refund this"], past, similarity, "semantic", 0.5)

        assert added == ["pay/refund"]

    def test_each_key_looks_up_and_the_union_is_returned(self):
        past = [
            replay.PastTask(keys=["refund a charge"], tools=["pay/refund"], clean=True),
            replay.PastTask(keys=["list devices"], tools=["it/devices"], clean=True),
        ]
        similarity = _similarity(["refund a charge", "list devices", "refund x", "devices x"])

        added = replay.recall(["refund x", "devices x"], past, similarity, "semantic", 0.5)

        assert added == ["pay/refund", "it/devices"]


class TestMeasure:
    def test_precision_coverage_and_rescues(self):
        results = [
            (["a", "x"], ["a", "b"], ["b"]),
            (["b"], ["b"], ["b"]),
        ]

        m = replay.measure(results)

        assert m["precision"] == pytest.approx(2 / 3, abs=1e-3)
        assert m["coverage"] == pytest.approx(0.75)
        assert m["wrong_per_task"] == pytest.approx(0.5)
        assert m["missed_tools"] == 2
        assert m["rescued"] == pytest.approx(0.5)

    def test_no_additions_score_zero(self):
        m = replay.measure([([], ["a"], ["a"])])

        assert m["precision"] == 0.0
        assert m["f1"] == 0.0


class TestScoreVariant:
    def test_clean_memory_drops_wrong_tasks_and_rounds_are_kept_apart(self):
        tasks = [
            _task(
                "r1", 1, 0, "Refund the double charge", ["refund"], ["pay/refund"], ["pay/refund"]
            ),
            _task("w1", 1, 0, "Refund a late fee", ["refund fee"], ["pay/void"], ["pay/fee"], 0.0),
            _task("r2", 2, 0, "Refund the duplicate", ["refund"], [], ["pay/refund"]),
            _task("r3", 3, 0, "Refund it again", ["refund"], [], ["pay/refund"]),
        ]
        summaries = {task["text"]: task["text"] for task in tasks}
        texts = replay._all_texts([tasks], summaries)
        similarity = _similarity(texts)

        clean = replay.score_variant([tasks], ("request", "semantic", "clean", 1), {}, similarity)
        everything = replay.score_variant(
            [tasks], ("request", "semantic", "all", 1), {}, similarity
        )

        assert clean["round 3 tasks"]["repeated"][0][0] == ["pay/refund"]
        assert "pay/void" in everything["round 3 tasks"]["repeated"][0][0]
        assert clean["round 3, repeated"]["rescued"] == 1.0

    def test_report_without_rounds_is_refused(self, tmp_path):
        path = tmp_path / "tasks.json"
        path.write_text('{"tasks": [{"task_id": "t"}]}')

        with pytest.raises(ValueError, match="no learning-curve rounds"):
            replay._load_tasks([str(path)])


class TestTwoHops:
    def test_edges_count_consecutive_calls(self):
        past = [
            replay.PastTask(keys=["a"], tools=["x", "y"], clean=True),
            replay.PastTask(keys=["b"], tools=["x", "y", "z"], clean=True),
        ]

        edges = replay.next_tool_edges(past)

        assert edges["x"]["y"] == 2
        assert edges["y"]["z"] == 1

    def test_walk_adds_frequent_next_tools_only(self):
        edges = {"x": {"y": 2, "w": 1}}
        edges = {tool: replay.Counter(nexts) for tool, nexts in edges.items()}

        assert replay.walk_next(["x"], edges) == ["y"]
        assert replay.walk_next(["x", "y"], edges) == []

"""Unit tests for scripts/graph/snapshot.py, including the leakage rule."""

import json
from pathlib import Path

import pytest
from graph.snapshot import (
    load_snapshot,
    snapshot_from_corpus,
    snapshot_hash,
    snapshot_json,
)

pytestmark = pytest.mark.unit

CORPUS_FILE: Path = Path(__file__).resolve().parents[2] / "fixtures" / "brain_eval" / "corpus.json"

# Fields that are ground truth or eval-only and must never reach the builder.
FORBIDDEN_KEYS: frozenset[str] = frozenset(
    {
        "tasks",
        "lookups",
        "collisions",
        "domain",
        "item_noun",
        "group",
        "padding",
        "reply",
        "returns",
        "generic",
        "read_only",
        "expected_tools",
        "expected_skills",
    }
)


def _all_keys(value: object) -> set[str]:
    keys: set[str] = set()
    if isinstance(value, dict):
        for key, inner in value.items():
            keys.add(key)
            if key != "input_schema":
                keys |= _all_keys(inner)
    elif isinstance(value, list):
        for inner in value:
            keys |= _all_keys(inner)
    return keys


@pytest.fixture(scope="module")
def corpus() -> dict:
    return json.loads(CORPUS_FILE.read_text(encoding="utf-8"))


class TestSnapshot:
    """A snapshot holds what the registry shows and nothing else."""

    def test_counts_match_the_corpus(self, corpus):
        snapshot = snapshot_from_corpus(corpus, source="corpus.json")
        assert snapshot.stats()["servers"] == len(corpus["servers"])
        assert snapshot.stats()["skills"] == len(corpus["skills"])
        assert snapshot.stats()["tools"] == sum(len(s["tools"]) for s in corpus["servers"])

    def test_no_eval_only_field_leaks(self, corpus):
        snapshot = snapshot_from_corpus(corpus, source="corpus.json")
        keys = _all_keys(json.loads(snapshot_json(snapshot)))
        assert not keys & FORBIDDEN_KEYS

    def test_skill_ground_truth_tools_are_dropped(self, corpus):
        snapshot = snapshot_from_corpus(corpus, source="corpus.json")
        assert all("tools" not in skill.model_dump() for skill in snapshot.skills)

    def test_hash_is_stable_across_input_order(self, corpus):
        reordered = dict(corpus, servers=list(reversed(corpus["servers"])))
        first = snapshot_json(snapshot_from_corpus(corpus, source="x"))
        second = snapshot_json(snapshot_from_corpus(reordered, source="x"))
        assert snapshot_hash(first) == snapshot_hash(second)

    def test_round_trip_keeps_the_hash(self, corpus, tmp_path):
        text = snapshot_json(snapshot_from_corpus(corpus, source="x"))
        path = tmp_path / "snapshot.json"
        path.write_text(text, encoding="utf-8", newline="\n")
        loaded, digest = load_snapshot(path)
        assert digest == snapshot_hash(text)
        assert snapshot_json(loaded) == text

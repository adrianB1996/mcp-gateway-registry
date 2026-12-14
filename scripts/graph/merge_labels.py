"""Merge synonym labels in an extraction (build step 4 of the plan).

Action, entity and capability labels are embedded, and pairs whose cosine
similarity is at least the merge threshold are joined (transitively). Each group
keeps its most frequent label, the shorter one on a tie. Pairs between the review
threshold and the merge threshold are only reported, for a person or a later
model pass to judge; nothing is merged on a guess.
"""

import json
import logging
import math
from collections import Counter
from pathlib import Path

import httpx

logger = logging.getLogger(__name__)

DEFAULT_EMBED_MODEL: str = "nomic-embed-text"
MERGE_THRESHOLD: float = 0.92
REVIEW_THRESHOLD: float = 0.85
EMBED_BATCH: int = 64
EMBED_TIMEOUT_SECONDS: float = 120.0
LABEL_KINDS: tuple[str, ...] = ("action", "entity", "capability")


def _cosine(
    a: list[float],
    b: list[float],
) -> float:
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return dot / norm if norm else 0.0


def label_counts(
    extraction: dict,
) -> dict[str, Counter[str]]:
    """Count how often each label of each kind appears in an extraction."""
    counts: dict[str, Counter[str]] = {kind: Counter() for kind in LABEL_KINDS}
    for server in extraction["servers"].values():
        counts["capability"].update(server["capabilities"])
        for tool in server["tools"]:
            counts["action"].update(tool["actions"])
            counts["entity"].update(tool["entities"])
    for skill in extraction["skills"].values():
        counts["action"].update(skill["actions"])
        counts["capability"].update(skill["capabilities"])
    return counts


def plan_merges(
    counts: Counter[str],
    vectors: dict[str, list[float]],
    merge_threshold: float = MERGE_THRESHOLD,
    review_threshold: float = REVIEW_THRESHOLD,
    same_verb: bool = False,
) -> tuple[dict[str, str], list[tuple[str, str, float]]]:
    """Return a label-to-canonical map and the borderline pairs for review.

    With ``same_verb``, two labels merge only if their first words match: short
    phrases embed close even when the verbs are opposite ("request code reviews"
    and "provide code reviews"), so such pairs are only reported.
    """
    labels = sorted(counts)
    parent = {label: label for label in labels}

    def find(label: str) -> str:
        while parent[label] != label:
            parent[label] = parent[parent[label]]
            label = parent[label]
        return label

    review = []
    for i, first in enumerate(labels):
        for second in labels[i + 1 :]:
            score = _cosine(vectors[first], vectors[second])
            verbs_match = first.split()[0] == second.split()[0]
            if score >= merge_threshold and (verbs_match or not same_verb):
                parent[find(first)] = find(second)
            elif score >= review_threshold:
                review.append((first, second, round(score, 3)))
    groups: dict[str, list[str]] = {}
    for label in labels:
        groups.setdefault(find(label), []).append(label)
    mapping = {}
    for members in groups.values():
        canonical = min(members, key=lambda label: (-counts[label], len(label), label))
        for label in members:
            if label != canonical:
                mapping[label] = canonical
    return mapping, sorted(review, key=lambda pair: -pair[2])


def apply_merges(
    extraction: dict,
    mappings: dict[str, dict[str, str]],
) -> dict:
    """Return a copy of the extraction with merged labels, duplicates removed."""

    def remap(values: list[str], kind: str) -> list[str]:
        mapped = [mappings[kind].get(value, value) for value in values]
        return list(dict.fromkeys(mapped))

    result = json.loads(json.dumps(extraction))
    for server in result["servers"].values():
        server["capabilities"] = remap(server["capabilities"], "capability")
        for tool in server["tools"]:
            tool["actions"] = remap(tool["actions"], "action")
            tool["entities"] = remap(tool["entities"], "entity")
    for skill in result["skills"].values():
        skill["actions"] = remap(skill["actions"], "action")
        skill["capabilities"] = remap(skill["capabilities"], "capability")
    return result


def embed_labels(
    labels: list[str],
    cache_file: Path,
    base_url: str,
    model: str = DEFAULT_EMBED_MODEL,
) -> dict[str, list[float]]:
    """Embed labels through Ollama, reusing vectors cached in ``cache_file``."""
    cache: dict[str, list[float]] = {}
    if cache_file.exists():
        cache = json.loads(cache_file.read_text(encoding="utf-8")).get(model, {})
    missing = [label for label in labels if label not in cache]
    with httpx.Client(base_url=base_url, timeout=EMBED_TIMEOUT_SECONDS) as client:
        for start in range(0, len(missing), EMBED_BATCH):
            batch = missing[start : start + EMBED_BATCH]
            response = client.post("/api/embed", json={"model": model, "input": batch})
            response.raise_for_status()
            cache.update(zip(batch, response.json()["embeddings"], strict=True))
    if missing:
        cache_file.parent.mkdir(parents=True, exist_ok=True)
        cache_file.write_text(json.dumps({model: cache}), encoding="utf-8")
    logger.info(f"Embedded {len(missing)} new labels; {len(labels) - len(missing)} from cache")
    return {label: cache[label] for label in labels}

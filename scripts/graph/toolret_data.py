"""Load ToolRet and embed it with the registry's own embedding model.

The data stays in the git-ignored scratchpad. The design is fixed in
``eval_docs/kg-ontology-search/toolret-plan.md``.
"""

import hashlib
import json
import logging
import re
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import polars as pl

logger = logging.getLogger(__name__)

NEAR_REPEAT: float = 0.95
PRACTICE_SHARE: int = 5  # one question in five
BATCH: int = 256
CHUNK: int = 2048


@dataclass
class Question:
    """One ToolRet question and the tools it needs."""

    id: str
    text: str
    tools: frozenset[str]

    @property
    def is_practice(self) -> bool:
        """Return True for the fixed fifth of the questions used to check the code."""
        return int(hashlib.sha256(self.id.encode()).hexdigest(), 16) % PRACTICE_SHARE == 0


def _parameter_names(
    doc: dict,
) -> list[str]:
    """Return a tool's parameter names from any of ToolRet's layouts."""
    names: list[str] = []
    for key in ("parameters", "required_parameters", "optional_parameters", "doc_arguments"):
        value = doc.get(key)
        if isinstance(value, dict):
            properties = value.get("properties")
            names.extend(properties if isinstance(properties, dict) else value)
        elif isinstance(value, list):
            names.extend(
                item["name"] for item in value if isinstance(item, dict) and "name" in item
            )
    return list(dict.fromkeys(str(name) for name in names))


def load_tools(
    folder: Path,
) -> tuple[dict[str, dict], dict[str, str]]:
    """Return every tool in the registry's shape by id, and the id of each published text."""
    tools, ids = {}, {}
    for path in sorted((folder / "tools").glob("*/*.parquet")):
        for tool_id, text in pl.read_parquet(path).select("id", "documentation").iter_rows():
            doc = json.loads(text)
            properties = {name: {} for name in _parameter_names(doc)}
            tools[tool_id] = {
                "name": str(doc["name"]),
                "description": str(doc.get("description") or ""),
                "inputSchema": {"properties": properties},
            }
            ids[json.dumps(doc, sort_keys=True)] = tool_id
    return tools, ids


def load_questions(
    folder: Path,
) -> list[Question]:
    """Return the test questions, without ToolRet's written hints."""
    questions = []
    for path in sorted((folder / "queries").glob("*/*.parquet")):
        for key, text, labels in pl.read_parquet(path).select("id", "query", "labels").iter_rows():
            needed = frozenset(label["id"] for label in json.loads(labels))
            questions.append(Question(key, text, needed))
    return questions


def load_training(
    folder: Path,
    ids: dict[str, str],
) -> list[Question]:
    """Return the training questions, one per distinct text."""
    found: dict[str, Question] = {}
    cache: dict[str, str] = {}
    for path in sorted((folder / "train").glob("*/*.parquet")):
        for key, text, docs in pl.read_parquet(path).select("id", "query", "positive").iter_rows():
            for doc in docs:
                if doc not in cache:
                    cache[doc] = ids[json.dumps(json.loads(doc), sort_keys=True)]
            found.setdefault(text, Question(key, text, frozenset(cache[doc] for doc in docs)))
    return list(found.values())


def embed(
    texts: list[str],
    model_dir: Path,
    cache: Path,
) -> np.ndarray:
    """Return unit vectors for the texts, reusing the cache when the texts are the same."""
    digest = hashlib.sha256("\0".join(texts).encode()).hexdigest()[:16]
    path = cache.with_name(f"{cache.name}-{digest}.npy")
    if path.exists():
        return np.load(path)
    from sentence_transformers import SentenceTransformer

    logger.info(f"Embedding {len(texts)} texts for {cache.name}. This may take several minutes.")
    model = SentenceTransformer(str(model_dir))
    vectors = model.encode(texts, batch_size=BATCH, normalize_embeddings=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    np.save(path, vectors)
    return vectors


def _plain(
    text: str,
) -> str:
    return re.sub(r"\W+", " ", text.lower()).strip()


def far_from_test(
    training: list[Question],
    vectors: np.ndarray,
    questions: list[Question],
    question_vectors: np.ndarray,
) -> np.ndarray:
    """Return a mask that drops training questions repeating, or nearly, a test question."""
    known = {_plain(question.text) for question in questions}
    keep = np.array([_plain(item.text) not in known for item in training])
    for start in range(0, len(training), CHUNK):
        part = slice(start, start + CHUNK)
        keep[part] &= (vectors[part] @ question_vectors.T).max(axis=1) < NEAR_REPEAT
    return keep

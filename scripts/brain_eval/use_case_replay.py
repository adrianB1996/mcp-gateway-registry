#!/usr/bin/env python3
"""Replay the learning-curve runs through memory keyed on a use case instead of a query.

Memory matches a new search to the caller's past searches by their query text
(finding 46), and the agent's queries are short ("refund payment tool"), so a
caller's other goals match too. This replay asks, without agent runs, whether a
richer key would separate goals: a summary of what the user is trying to do,
which the search tool could take as an optional ``use_case``.

For each run and caller, memory holds the tasks of the earlier rounds: their key
texts and the tools the task called. Each later task looks memory up and gets the
tools of the past tasks that match well enough. Keys:

- ``query``: the task's search queries, one lookup per search (memory today);
- ``request``: the user's request as the task states it (the best summary);
- ``summary``: a one-sentence summary a model wrote from the request, as an
  agent would fill ``use_case``.

Matching: ``semantic`` (cosine of the registry's embeddings), ``lexical``
(TF-IDF cosine over words and ids) and ``hybrid`` (their mean). Memory keeps
every past task (``all``) or only cleanly completed ones (``clean``, the ceiling
of finding 46). Each variant's threshold is chosen on round 2 (memory from round
1) and reported on round 3 (memory from rounds 1 and 2).

Steps:
1. ``summaries``: ask a local model for each request's use-case summary.
2. ``texts``: write every key text for embedding, and embed.py beside it; then
   ``docker exec -i <registry> /app/.venv/bin/python - < embed.py < texts.json > vectors.json``
3. ``score``: replay and score every variant.

Example usage:
    uv run python scripts/brain_eval/use_case_replay.py summaries <b-1>/tasks.json --output summaries.json
    uv run python scripts/brain_eval/use_case_replay.py texts <b-1>/tasks.json <b-2>/tasks.json \\
        --summaries summaries.json --output texts.json
    uv run python scripts/brain_eval/use_case_replay.py score <b-1>/tasks.json <b-2>/tasks.json \\
        --summaries summaries.json --texts texts.json --vectors vectors.json --output result.json
"""

import argparse
import json
import logging
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
DEFAULT_MODEL: str = "gemma4:12b"
MODEL_TIMEOUT_SECONDS: float = 120.0
MAX_TOOLS: int = 8
TUNING_ROUND: int = 2
REPORT_ROUND: int = 3
THRESHOLDS: tuple[float, ...] = tuple(round(0.05 * step, 2) for step in range(2, 19))
KEYS: tuple[str, ...] = ("query", "request", "summary")
MATCHERS: tuple[str, ...] = ("semantic", "lexical", "hybrid")
MEMORIES: tuple[str, ...] = ("all", "clean")
# Two hops: from each recalled tool, follow the caller's tool -> next tool edges.
HOPS: tuple[int, ...] = (1, 2)
NEXT_TOOLS_PER_TOOL: int = 2
MIN_EDGE_COUNT: int = 2
MAX_NEXT_TOOLS: int = 4
STOPWORDS: frozenset[str] = frozenset(
    "a an and are as at be by for from has have i in is it its of on or our please "
    "the their them they this to was we what with you your".split()
)
# Worded as the search tool's use_case option would be, so the model writes what
# an agent following it would.
SUMMARY_PROMPT: str = (
    "You are an assistant about to search a tool registry for tools that can do what the "
    "user asked. The search takes an optional use_case: a one-sentence summary of what the "
    "user is trying to do, in your own words, naming the kind of task and the things it is "
    "about. Write the use_case for this request. Reply with the sentence only.\n\n"
    "User request: {request}"
)


class PastTask(BaseModel):
    """One task of an earlier round, as memory holds it."""

    keys: list[str]
    tools: list[str]
    clean: bool


class Lookup(BaseModel):
    """One later task looking memory up."""

    task_id: str
    round: int
    held_out: bool
    keys: list[str]
    expected: list[str]
    missing: list[str]


# Per looked-up task: the tools memory added, the tools the task expects, and the
# expected tools the agent did not call in the replayed run.
Result = tuple[list[str], list[str], list[str]]


def tokens(
    text: str,
) -> list[str]:
    """Lower-case words and ids, without stopwords."""
    words = re.findall(r"[a-z0-9][a-z0-9\-_/.]*", text.lower())
    return [word.strip(".") for word in words if word not in STOPWORDS]


def cosine(
    a: list[float] | dict[str, float],
    b: list[float] | dict[str, float],
) -> float:
    """Cosine similarity of two dense vectors or two sparse word weights."""
    if isinstance(a, dict) and isinstance(b, dict):
        dot = sum(weight * b.get(word, 0.0) for word, weight in a.items())
        norm_a = math.sqrt(sum(w * w for w in a.values()))
        norm_b = math.sqrt(sum(w * w for w in b.values()))
    else:
        dot = sum(x * y for x, y in zip(a, b, strict=True))
        norm_a = math.sqrt(sum(x * x for x in a))
        norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class Similarity:
    """Scores two key texts by meaning, by words, or both."""

    def __init__(
        self,
        vectors: dict[str, list[float]],
        texts: list[str],
    ) -> None:
        self._vectors = vectors
        frequency: Counter[str] = Counter()
        for text in set(texts):
            frequency.update(set(tokens(text)))
        count = max(len(set(texts)), 1)
        self._idf = {word: math.log((1 + count) / (1 + n)) + 1.0 for word, n in frequency.items()}
        self._weights: dict[str, dict[str, float]] = {}
        self._scores: dict[tuple[str, str, str], float] = {}

    def _tfidf(
        self,
        text: str,
    ) -> dict[str, float]:
        if text not in self._weights:
            counts = Counter(tokens(text))
            self._weights[text] = {w: n * self._idf.get(w, 1.0) for w, n in counts.items()}
        return self._weights[text]

    def score(
        self,
        matcher: str,
        a: str,
        b: str,
    ) -> float:
        """Similarity of two texts with ``semantic``, ``lexical`` or ``hybrid``."""
        cache_key = (matcher, a, b)
        if cache_key not in self._scores:
            self._scores[cache_key] = self._score(matcher, a, b)
        return self._scores[cache_key]

    def _score(
        self,
        matcher: str,
        a: str,
        b: str,
    ) -> float:
        if matcher == "lexical":
            return cosine(self._tfidf(a), self._tfidf(b))
        semantic = cosine(self._vectors[a], self._vectors[b])
        if matcher == "semantic":
            return semantic
        return (semantic + cosine(self._tfidf(a), self._tfidf(b))) / 2


def recall(
    lookup_keys: list[str],
    past: list[PastTask],
    similarity: Similarity,
    matcher: str,
    threshold: float,
) -> list[str]:
    """Tools of the past tasks any lookup key matches, most often seen first.

    Each lookup key is one lookup, as each search is; the task gets the union.
    """
    added: list[str] = []
    for key in lookup_keys:
        counts: Counter[str] = Counter()
        for task in past:
            best = max(similarity.score(matcher, key, other) for other in task.keys)
            if best >= threshold:
                counts.update(task.tools)
        ranked = sorted(counts, key=lambda tool: (-counts[tool], tool))[:MAX_TOOLS]
        added.extend(tool for tool in ranked if tool not in added)
    return added


def next_tool_edges(
    past: list[PastTask],
) -> dict[str, Counter[str]]:
    """How often each tool was followed by each other tool, over the past tasks' calls."""
    edges: dict[str, Counter[str]] = defaultdict(Counter)
    for task in past:
        for first, second in zip(task.tools, task.tools[1:], strict=False):
            edges[first][second] += 1
    return edges


def walk_next(
    added: list[str],
    edges: dict[str, Counter[str]],
) -> list[str]:
    """The second hop: likely next tools after the recalled ones, not already recalled.

    From each recalled tool, the ``NEXT_TOOLS_PER_TOOL`` most frequent next tools
    seen at least ``MIN_EDGE_COUNT`` times; at most ``MAX_NEXT_TOOLS`` in all.
    """
    extra: list[str] = []
    for tool in added:
        for following, count in edges.get(tool, Counter()).most_common(NEXT_TOOLS_PER_TOOL):
            if count >= MIN_EDGE_COUNT and following not in added and following not in extra:
                extra.append(following)
    return extra[:MAX_NEXT_TOOLS]


def measure(
    results: list[Result],
) -> dict[str, float]:
    """Pooled precision, mean coverage of expected tools, additions per task, and rescues.

    Args:
        results: Per task, the tools memory added, the tools the task expects and
            the expected tools the agent missed. ``rescued`` is the share of the
            missed tools that memory added.
    """
    added = sum(len(tools) for tools, _, _ in results)
    right = sum(len(set(tools) & set(expected)) for tools, expected, _ in results)
    missing = sum(len(miss) for _, _, miss in results)
    rescued = sum(len(set(tools) & set(miss)) for tools, _, miss in results)
    n = max(len(results), 1)
    coverage = sum(len(set(t) & set(e)) / len(e) for t, e, _ in results if e) / n
    precision = right / added if added else 0.0
    f1 = 2 * precision * coverage / (precision + coverage) if precision + coverage else 0.0
    return {
        "tasks": len(results),
        "additions_per_task": round(added / n, 3),
        "wrong_per_task": round((added - right) / n, 3),
        "precision": round(precision, 3),
        "coverage": round(coverage, 3),
        "full_coverage": round(sum(1 for t, e, _ in results if set(e) <= set(t)) / n, 3),
        "missed_tools": missing,
        "rescued": round(rescued / missing, 3) if missing else 0.0,
        "f1": round(f1, 3),
    }


def _task_keys(
    task: dict[str, Any],
    key: str,
    summaries: dict[str, str],
) -> list[str]:
    if key == "query":
        return list(dict.fromkeys(task["searches"]))
    if key == "request":
        return [task["text"]]
    return [summaries[task["text"]]]


def _memory_and_lookups(
    tasks: list[dict[str, Any]],
    key: str,
    summaries: dict[str, str],
    before_round: int,
) -> tuple[dict[int, list[PastTask]], list[Lookup]]:
    """Per caller, the tasks before ``before_round``; and that round's tasks as lookups."""
    memory: dict[int, list[PastTask]] = defaultdict(list)
    lookups = []
    for task in tasks:
        keys = _task_keys(task, key, summaries)
        if task["round"] < before_round and keys and task["called"]:
            memory[task["caller"]].append(
                PastTask(
                    keys=keys,
                    tools=list(dict.fromkeys(task["called"])),
                    clean=task["clean_completed"] >= 1.0,
                )
            )
        elif task["round"] == before_round and keys:
            lookups.append(
                Lookup(
                    task_id=f"{task['caller']}:{task['task_id']}",
                    round=task["round"],
                    held_out=bool(task.get("held_out")),
                    keys=keys,
                    expected=list(task["expected_tools"]),
                    missing=list(task.get("missing", [])),
                )
            )
    return memory, lookups


def _variant_results(
    runs: list[list[dict[str, Any]]],
    variant: tuple[str, str, str, int],
    summaries: dict[str, str],
    similarity: Similarity,
    round_number: int,
    threshold: float,
) -> dict[str, list[Result]]:
    """Additions and expected tools per task of ``round_number``, repeated and held-out apart."""
    key, matcher, kept, hops = variant
    out: dict[str, list[Result]] = defaultdict(list)
    for tasks in runs:
        memory, lookups = _memory_and_lookups(tasks, key, summaries, round_number)
        for lookup in lookups:
            caller = int(lookup.task_id.split(":", 1)[0])
            past = [p for p in memory[caller] if kept == "all" or p.clean]
            added = recall(lookup.keys, past, similarity, matcher, threshold)
            if hops == 2:
                added = added + walk_next(added, next_tool_edges(past))
            result = (added, lookup.expected, lookup.missing)
            out["held-out" if lookup.held_out else "repeated"].append(result)
    return out


def score_variant(
    runs: list[list[dict[str, Any]]],
    variant: tuple[str, str, str, int],
    summaries: dict[str, str],
    similarity: Similarity,
) -> dict[str, Any]:
    """Choose the threshold on round 2 by F1, then measure round 3 at it."""
    grid = {}
    for threshold in THRESHOLDS:
        tuned = _variant_results(runs, variant, summaries, similarity, TUNING_ROUND, threshold)
        grid[threshold] = measure(tuned["repeated"])
    best = max(THRESHOLDS, key=lambda t: (grid[t]["f1"], t))
    final = _variant_results(runs, variant, summaries, similarity, REPORT_ROUND, best)
    return {
        "threshold": best,
        "round 2, repeated": grid[best],
        "round 3, repeated": measure(final["repeated"]),
        "round 3, held-out": measure(final["held-out"]),
        "grid": {str(t): grid[t] for t in THRESHOLDS},
        "round 3 tasks": {slice_name: final[slice_name] for slice_name in ("repeated", "held-out")},
    }


def _load_tasks(
    paths: list[str],
    exclude_goals: frozenset[str] = frozenset(),
) -> list[list[dict[str, Any]]]:
    runs = []
    for path in paths:
        report = json.loads(Path(path).read_text(encoding="utf-8"))
        tasks = [
            task
            for task in report["tasks"]
            if task.get("round") is not None and task["goal_id"] not in exclude_goals
        ]
        if not tasks:
            raise ValueError(f"{path} has no learning-curve rounds; use a --rounds report")
        runs.append(tasks)
    return runs


def _summaries(
    args: argparse.Namespace,
) -> None:
    requests = sorted({task["text"] for tasks in _load_tasks(args.reports) for task in tasks})
    start = time.time()
    summaries: dict[str, str] = {}
    with httpx.Client(timeout=MODEL_TIMEOUT_SECONDS) as client:
        for request in requests:
            body = {
                "model": args.model,
                "messages": [{"role": "user", "content": SUMMARY_PROMPT.format(request=request)}],
                "stream": False,
                "think": False,
                "options": {"temperature": 0.0, "seed": 0, "num_batch": 512},
            }
            response = client.post(f"{args.ollama_url}/api/chat", json=body)
            response.raise_for_status()
            summaries[request] = response.json()["message"]["content"].strip()
            logger.debug(f"{request!r} -> {summaries[request]!r}")
    output = {"model": args.model, "prompt": SUMMARY_PROMPT, "summaries": summaries}
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    logger.info(f"Wrote {len(summaries)} summaries in {time.time() - start:.1f} s")


def _all_texts(
    runs: list[list[dict[str, Any]]],
    summaries: dict[str, str],
) -> list[str]:
    texts = set()
    for tasks in runs:
        for task in tasks:
            for key in KEYS:
                texts.update(_task_keys(task, key, summaries))
    return sorted(texts)


def _read_summaries(
    path: str,
) -> dict[str, str]:
    return json.loads(Path(path).read_text(encoding="utf-8"))["summaries"]


def _texts(
    args: argparse.Namespace,
) -> None:
    from brain_eval.memory_replay import EMBED_SNIPPET

    texts = _all_texts(_load_tasks(args.reports), _read_summaries(args.summaries))
    Path(args.output).write_text(json.dumps(texts, indent=2), encoding="utf-8")
    Path(args.output).with_name("embed.py").write_text(EMBED_SNIPPET, encoding="utf-8")
    logger.info(f"Wrote {len(texts)} distinct key texts and embed.py next to them")


def _print(
    results: dict[str, dict[str, Any]],
) -> None:
    print(
        "variant (key/matcher/memory/hops)    thr  | round 3 repeated: prec cover rescued wrong/task"
        " | held-out: prec wrong/task"
    )
    for name, result in results.items():
        rep = result["round 3, repeated"]
        held = result["round 3, held-out"]
        print(
            f"{name:34s} {result['threshold']:.2f} | {rep['precision']:22.3f} "
            f"{rep['coverage']:5.3f} {rep['rescued']:7.3f} {rep['wrong_per_task']:10.2f} | "
            f"{held['precision']:14.3f} {held['wrong_per_task']:10.2f}"
        )


def _score(
    args: argparse.Namespace,
) -> None:
    exclude = frozenset(goal for goal in args.exclude_goals.split(",") if goal)
    runs = _load_tasks(args.reports, exclude)
    summaries = _read_summaries(args.summaries)
    texts = json.loads(Path(args.texts).read_text(encoding="utf-8"))
    vectors = json.loads(Path(args.vectors).read_text(encoding="utf-8"))
    if len(texts) != len(vectors):
        raise ValueError(f"{len(texts)} texts but {len(vectors)} vectors; embed texts.json again")
    by_text = dict(zip(texts, vectors, strict=True))
    start = time.time()
    results = {}
    for key in KEYS:
        key_texts = [
            t for tasks in runs for task in tasks for t in _task_keys(task, key, summaries)
        ]
        similarity = Similarity(by_text, key_texts)
        for matcher in MATCHERS:
            for kept in MEMORIES:
                for hops in HOPS:
                    name = f"{key}/{matcher}/{kept}/{hops}hop"
                    variant = (key, matcher, kept, hops)
                    results[name] = score_variant(runs, variant, summaries, similarity)
                    logger.info(f"Scored {name}")
    output = {
        "reports": args.reports,
        "excluded_goals": sorted(exclude),
        "max_tools": MAX_TOOLS,
        "results": results,
    }
    Path(args.output).write_text(json.dumps(output, indent=2), encoding="utf-8")
    _print(results)
    logger.info(f"Scored {len(results)} variants in {time.time() - start:.1f} s")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__.split("\n", 1)[0],
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__.split("Example usage:", 1)[1],
    )
    parser.add_argument("--debug", action="store_true", help="Log at DEBUG level")
    commands = parser.add_subparsers(dest="command", required=True)
    summaries = commands.add_parser("summaries", help="Ask a model for each request's use case")
    summaries.add_argument("reports", nargs="+", help="Learning-curve tasks.json reports")
    summaries.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    summaries.add_argument("--model", default=DEFAULT_MODEL)
    summaries.add_argument("--output", required=True)
    texts = commands.add_parser("texts", help="Write every key text for embedding")
    texts.add_argument("reports", nargs="+")
    texts.add_argument("--summaries", required=True)
    texts.add_argument("--output", required=True)
    score = commands.add_parser("score", help="Replay and score every variant")
    score.add_argument("reports", nargs="+")
    score.add_argument("--summaries", required=True)
    score.add_argument("--texts", required=True)
    score.add_argument("--vectors", required=True, help="Vectors for texts.json, in order")
    score.add_argument(
        "--exclude-goals",
        default="",
        help="Comma-separated goal ids to leave out, such as goals the test cannot pass",
    )
    score.add_argument("--output", required=True)
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    commands = {"summaries": _summaries, "texts": _texts, "score": _score}
    try:
        commands[args.command](args)
    except (ValueError, KeyError, httpx.HTTPError) as error:
        logger.error(f"{args.command} failed: {error}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

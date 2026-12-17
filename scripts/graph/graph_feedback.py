"""Feedback for graph search: learned SOLVED_BY and NEXT counts, per caller.

Implements the plan's Feedback section (next steps, step 3) with the registry's
own pieces, so graph search learns from exactly the signal memory learns from:

- Implicit, the main signal: every graph search is recorded with its caller,
  time and vectors. ``learn`` reads the caller's audited tool calls through the
  gateway and links them to searches with the registry's chain rule
  (``registry.brain.learning.learn``), with the registry's default thresholds.
- Explicit: ``explicit`` marks a search solved or not, as
  ``provide_feedback(search_id, solved, note)`` or ``previous_solved`` would.

What feedback changes is only counts, never the extracted ontology:

- SOLVED_BY: past searches by the same caller whose use case (or, without one,
  whose query) matches this one, with the registry's memory scores and
  thresholds, add their score to each tool they led to. A search marked
  unsolved subtracts instead. The sum is scaled to a maximum of 1.
- NEXT: consecutive tool calls within learned chains, counted as links for
  Personalized PageRank.

Benchmark scores are never fed back: a deployment has no test to say what worked.
"""

import json
import logging
import secrets
from collections import defaultdict
from datetime import UTC, datetime, timedelta
from pathlib import Path

from registry.brain.constants import (
    OUTCOME_SUCCEEDED,
)
from registry.brain.learning import (
    Call,
    ChainRule,
    learn,
)
from registry.brain.memory import (
    cosine,
    use_case_scores,
)
from registry.brain.schemas import SearchRecord

logger = logging.getLogger(__name__)

# The registry's defaults (registry/core/config.py), so both learners match.
CHAIN_RULE: ChainRule = ChainRule(
    chain_gap_seconds=15.0,
    chain_max_searches=5,
    idle_seconds=30.0,
    window_seconds=240 * 60.0,
)
USE_CASE_MIN_SCORE: float = 0.3
QUERY_MIN_SCORE: float = 0.5
SEARCH_ID_PREFIX: str = "gsrch_"
SEARCH_ID_BYTES: int = 16


def tool_id(
    route: str,
    tool: str,
) -> str:
    """Return the graph's id for a tool on a server path."""
    return f"{route.rstrip('/')}/{tool}"


class FeedbackStore:
    """Graph searches, what they led to, and explicit verdicts, saved to one JSON file."""

    def __init__(
        self,
        path: Path,
    ) -> None:
        self._path = path
        self.records: list[SearchRecord] = []
        self.explicit_verdicts: dict[str, bool] = {}
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            self.records = [SearchRecord.model_validate(doc) for doc in data["records"]]
            self.explicit_verdicts = data["explicit"]
        logger.info(f"Feedback store: {len(self.records)} searches from {path}")

    def _save(self) -> None:
        data = {
            "records": [record.model_dump(mode="json") for record in self.records],
            "explicit": self.explicit_verdicts,
        }
        self._path.write_text(json.dumps(data), encoding="utf-8")

    def record(
        self,
        caller: str,
        vector: list[float],
        use_case_vector: list[float] | None,
        use_case_terms: list[str],
    ) -> str:
        """Store one search and return its search_id."""
        search_id = SEARCH_ID_PREFIX + secrets.token_hex(SEARCH_ID_BYTES)
        self.records.append(
            SearchRecord(
                search_id=search_id,
                caller=caller,
                created_at=datetime.now(UTC),
                vector=vector,
                use_case_vector=use_case_vector,
                use_case_terms=use_case_terms,
            )
        )
        self._save()
        return search_id

    def callers(self) -> set[str]:
        """Every caller with at least one search."""
        return {record.caller for record in self.records}

    def oldest_open(
        self,
        caller: str,
    ) -> datetime | None:
        """When the caller's oldest unlearned search was made, or None."""
        times = [r.created_at for r in self.records if r.caller == caller and r.outcome is None]
        return min(times) if times else None

    def learn(
        self,
        caller: str,
        calls: list[Call],
        now: datetime,
    ) -> int:
        """Link one caller's calls to their closed searches; return how many were learned."""
        mine = [record for record in self.records if record.caller == caller]
        learned = {r.search_id: r for r in learn(mine, calls, CHAIN_RULE, now)}
        if learned:
            self.records = [learned.get(r.search_id, r) for r in self.records]
            self._save()
        return len(learned)

    def explicit(
        self,
        search_id: str,
        solved: bool,
    ) -> bool:
        """Record an explicit verdict; return False for an unknown search_id."""
        if not any(record.search_id == search_id for record in self.records):
            return False
        self.explicit_verdicts[search_id] = solved
        self._save()
        return True

    def _learned(
        self,
        caller: str,
    ) -> list[SearchRecord]:
        return [
            record
            for record in self.records
            if record.caller == caller and record.outcome == OUTCOME_SUCCEEDED and record.used
        ]

    def solved_by(
        self,
        caller: str,
        vector: list[float],
        use_case_vector: list[float] | None,
        use_case_terms: list[str],
    ) -> dict[str, float]:
        """SOLVED_BY boost per tool id for one search, scaled to a maximum of 1."""
        past = self._learned(caller)
        if not past:
            return {}
        if use_case_vector is not None:
            scores = use_case_scores(past, use_case_vector, use_case_terms)
            floor = USE_CASE_MIN_SCORE
        else:
            scores = [cosine(record.vector, vector) for record in past]
            floor = QUERY_MIN_SCORE
        boost: dict[str, float] = defaultdict(float)
        for record, score in zip(past, scores, strict=True):
            if score < floor:
                continue
            sign = -1.0 if self.explicit_verdicts.get(record.search_id) is False else 1.0
            for ref in {(ref.route, ref.tool) for ref in record.used}:
                boost[tool_id(*ref)] += sign * score
        peak = max((value for value in boost.values() if value > 0), default=0.0)
        if peak <= 0:
            return {}
        return {tool: value / peak for tool, value in boost.items()}

    def next_links(
        self,
        caller: str,
    ) -> dict[str, dict[str, float]]:
        """NEXT counts between consecutive tools in the caller's learned chains."""
        links: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for record in self._learned(caller):
            if self.explicit_verdicts.get(record.search_id) is False:
                continue
            chain = [tool_id(ref.route, ref.tool) for ref in record.used]
            for a, b in zip(chain, chain[1:], strict=False):
                if a != b:
                    links[a][b] += 1.0
        return {a: dict(out) for a, out in links.items()}


def learn_window(
    oldest: datetime,
) -> datetime:
    """Start of the audit window to read for a caller's oldest open search."""
    return oldest - timedelta(seconds=1)

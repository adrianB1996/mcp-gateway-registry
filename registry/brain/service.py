"""The brain's service: record searches, build worked_before, and run learning."""

import asyncio
import contextlib
import logging
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from ..core.config import settings
from .access import visible_tools
from .constants import (
    NO_USER_NAMES,
    OUTCOME_SUCCEEDED,
    OUTCOME_UNUSED,
    SEARCH_ID_BYTES,
    SEARCH_ID_PREFIX,
)
from .learning import ChainRule, learn
from .memory import worked_before
from .repository import BrainRepository
from .schemas import LearnResult, SearchRecord

logger = logging.getLogger(__name__)


def _caller(
    user_context: dict,
) -> str | None:
    """The username the brain keys memory by, or None for a caller who names nobody."""
    username = str(user_context.get("username") or "").strip()
    return None if username.lower() in NO_USER_NAMES else username


def _chain_rule() -> ChainRule:
    return ChainRule(
        chain_gap_seconds=settings.brain_chain_gap_seconds,
        chain_max_searches=settings.brain_chain_max_searches,
        idle_seconds=settings.brain_idle_seconds,
        window_seconds=settings.brain_report_window_minutes * 60.0,
    )


def _gateway_paths() -> set[str]:
    return {path.strip() for path in settings.brain_gateway_server_paths.split(",") if path.strip()}


class BrainService:
    """Personal memory for one registry process."""

    def __init__(
        self,
        repository: BrainRepository | None = None,
    ) -> None:
        self._repository = repository or BrainRepository()
        self._indexes_ready = False
        self._learn_task: asyncio.Task | None = None

    async def _ensure_indexes(self) -> None:
        if not self._indexes_ready:
            await self._repository.ensure_indexes(settings.brain_search_retention_days)
            self._indexes_ready = True

    async def record_and_recall(
        self,
        user_context: dict,
        query_vector: list[float],
    ) -> dict[str, Any] | None:
        """Record a search and return its id with what worked before for the caller.

        Returns:
            ``{"search_id": ..., "worked_before": [...]}``, or None for a caller
            who names nobody, from whom the brain neither learns nor recalls.
        """
        caller = _caller(user_context)
        if caller is None:
            return None
        await self._ensure_indexes()
        started = time.perf_counter()
        record = SearchRecord(
            search_id=SEARCH_ID_PREFIX + secrets.token_hex(SEARCH_ID_BYTES),
            caller=caller,
            created_at=datetime.now(UTC),
            vector=query_vector,
        )
        past = await self._repository.learned_records(caller, settings.brain_max_records)
        await self._repository.insert(record)
        entries = await self._entries(past, query_vector, user_context)
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.debug(
            f"Brain: {len(past)} past searches, {len(entries)} entries, {elapsed_ms:.1f} ms"
        )
        return {"search_id": record.search_id, "worked_before": entries}

    async def _entries(
        self,
        past: list[SearchRecord],
        query_vector: list[float],
        user_context: dict,
    ) -> list[dict[str, Any]]:
        entry = worked_before(
            past,
            query_vector,
            min_score=settings.brain_min_score,
            min_obs=settings.brain_inferred_min_obs,
            max_tools=settings.brain_max_tools,
        )
        if entry is None:
            return []
        tools = await visible_tools(entry.tools, user_context)
        if not tools:
            return []
        return [entry.model_copy(update={"tools": tools}).model_dump()]

    async def learn(
        self,
        now: datetime | None = None,
    ) -> LearnResult:
        """Match every caller's audited tool calls to their searches whose chains have closed."""
        now = now or datetime.now(UTC)
        await self._ensure_indexes()
        started = time.perf_counter()
        callers = await self._repository.callers_to_learn()
        learned_total: list[SearchRecord] = []
        still_open = 0
        for caller, oldest in callers.items():
            records = await self._repository.records_since(caller, oldest)
            until = now + timedelta(seconds=1)
            calls = await self._repository.audit_calls(caller, oldest, until, _gateway_paths())
            learned = learn(records, calls, _chain_rule(), now)
            await self._repository.save_learned(learned)
            learned_total += learned
            still_open += sum(1 for r in records if r.outcome is None) - len(learned)
        result = LearnResult(
            callers=len(callers),
            searches_learned=len(learned_total),
            succeeded=sum(1 for r in learned_total if r.outcome == OUTCOME_SUCCEEDED),
            failed=0,
            unused=sum(1 for r in learned_total if r.outcome == OUTCOME_UNUSED),
            still_open=still_open,
        )
        elapsed = time.perf_counter() - started
        logger.info(f"Brain learning pass in {elapsed:.1f} s: {result.model_dump()}")
        return result

    async def delete_history(
        self,
        user_context: dict,
    ) -> int:
        """Delete the caller's own search history; returns how many records went."""
        caller = _caller(user_context)
        if caller is None:
            return 0
        return await self._repository.delete_caller(caller)

    async def _learn_forever(
        self,
        interval_seconds: int,
    ) -> None:
        while True:
            await asyncio.sleep(interval_seconds)
            try:
                await self.learn()
            except Exception:
                logger.exception("Brain learning pass failed; retrying at the next interval")

    def start(self) -> None:
        """Start the background learning timer, unless its interval is 0."""
        interval = settings.brain_learn_interval_seconds
        if interval > 0 and self._learn_task is None:
            self._learn_task = asyncio.create_task(self._learn_forever(interval))
            logger.info(f"Brain learning runs every {interval} s")

    async def stop(self) -> None:
        """Stop the background learning timer."""
        if self._learn_task is not None:
            self._learn_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._learn_task
            self._learn_task = None


_service: BrainService | None = None


def get_brain_service() -> BrainService:
    """The process's brain service."""
    global _service
    if _service is None:
        _service = BrainService()
    return _service

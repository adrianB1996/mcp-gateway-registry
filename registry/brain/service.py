"""The brain's service: record searches, build worked_before, and run learning."""

import asyncio
import contextlib
import logging
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from ..core.config import settings
from .access import visible_skill, visible_tools
from .constants import (
    NO_USER_NAMES,
    OUTCOME_SUCCEEDED,
    OUTCOME_UNUSED,
    SEARCH_ID_BYTES,
    SEARCH_ID_PREFIX,
    SKILL_MIN_COVER,
    SKILL_SEARCH_RESULTS,
)
from .learning import Call, ChainRule, learn
from .memory import (
    cosine,
    use_case_scores,
    worked_before_flows,
    worked_before_scored,
)
from .repository import BrainRepository
from .schemas import (
    LearnResult,
    SearchRecord,
    SharedUseCase,
    ShareResult,
    SkillLinks,
    SkillRead,
    SkillStep,
    ToolRef,
    UseCase,
)
from .shared import (
    hybrid_scores,
    join_records,
    shared_entries,
    visible,
)
from .skills import (
    best_skill,
    content_hash,
    reads_with_calls,
    skill_steps,
    tools_used_with,
)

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
    """Personal memory, and shared use cases when they are on, for one registry process."""

    def __init__(
        self,
        repository: BrainRepository | None = None,
    ) -> None:
        self._repository = repository or BrainRepository()
        self._indexes_ready = False
        self._learn_task: asyncio.Task | None = None
        self._use_cases: list[SharedUseCase] = []
        self._use_cases_read_at: float | None = None
        self._skill_links: list[SkillLinks] = []
        self._skill_links_read_at: float | None = None

    async def _ensure_indexes(self) -> None:
        if not self._indexes_ready:
            await self._repository.ensure_indexes(settings.brain_search_retention_days)
            self._indexes_ready = True

    async def record_and_recall(
        self,
        user_context: dict,
        query_vector: list[float],
        use_case: UseCase | None = None,
    ) -> dict[str, Any] | None:
        """Record a search and return its id with what worked before for the caller.

        With a use case, the search is matched to the caller's past searches
        that had one, by their use cases (hybrid). Without one, it is matched
        to all their past searches by query vector.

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
            use_case_vector=use_case.vector if use_case else None,
            use_case_terms=use_case.terms if use_case else [],
        )
        past = await self._repository.learned_records(caller, settings.brain_max_records)
        await self._repository.insert(record)
        entries = await self._entries(past, query_vector, use_case, user_context)
        if use_case and settings.brain_shared_enabled:
            entries += await self._shared(caller, use_case, user_context)
        if settings.brain_skill_links_enabled:
            entries = await self._name_skills(entries, user_context)
        for entry in entries:
            if entry.get("skill") is None:
                entry.pop("skill", None)
        elapsed_ms = (time.perf_counter() - started) * 1000
        logger.debug(
            f"Brain: {len(past)} past searches, {len(entries)} entries, {elapsed_ms:.1f} ms"
        )
        return {"search_id": record.search_id, "worked_before": entries}

    async def _entries(
        self,
        past: list[SearchRecord],
        query_vector: list[float],
        use_case: UseCase | None,
        user_context: dict,
    ) -> list[dict[str, Any]]:
        if use_case:
            scores = use_case_scores(past, use_case.vector, use_case.terms)
            min_score = settings.brain_use_case_min_score
        else:
            scores = [cosine(record.vector, query_vector) for record in past]
            min_score = settings.brain_min_score
        if settings.brain_max_flows:
            found = worked_before_flows(
                past,
                scores,
                min_score=min_score,
                min_obs=settings.brain_inferred_min_obs,
                max_tools=settings.brain_max_tools,
                max_flows=settings.brain_max_flows,
            )
        else:
            entry = worked_before_scored(
                past,
                scores,
                min_score=min_score,
                min_obs=settings.brain_inferred_min_obs,
                max_tools=settings.brain_max_tools,
            )
            found = [entry] if entry else []
        entries = []
        for entry in found:
            tools = await visible_tools(entry.tools, user_context)
            if tools:
                entries.append(entry.model_copy(update={"tools": tools}).model_dump())
        return entries

    async def _current_use_cases(self) -> list[SharedUseCase]:
        """The process's copy of the shared use cases, read again once it is older than the refresh."""
        age = (
            None if self._use_cases_read_at is None else time.monotonic() - self._use_cases_read_at
        )
        if age is None or age > settings.brain_shared_refresh_seconds:
            self._use_cases = await self._repository.load_use_cases(
                settings.brain_shared_max_use_cases
            )
            self._use_cases_read_at = time.monotonic()
        return self._use_cases

    async def _shared(
        self,
        caller: str,
        use_case: UseCase,
        user_context: dict,
    ) -> list[dict[str, Any]]:
        use_cases = await self._current_use_cases()
        if not use_cases:
            return []
        found = shared_entries(
            use_cases,
            hybrid_scores(use_cases, use_case.vector, use_case.terms),
            caller,
            min_score=settings.brain_shared_min_score,
            min_users=settings.brain_shared_min_users,
            max_tools=settings.brain_max_tools,
            max_entries=settings.brain_shared_max_entries,
        )
        entries = []
        for entry in found:
            tools = await visible_tools(entry.tools, user_context)
            if tools:
                entries.append(entry.model_copy(update={"tools": tools}).model_dump())
        return entries

    async def use_cases(self) -> list[SharedUseCase]:
        """The shared use cases as stored, most recently updated first."""
        return await self._repository.load_use_cases(settings.brain_shared_max_use_cases)

    async def delete_use_cases(self) -> int:
        """Delete every shared use case, so sharing starts again from the searches kept."""
        deleted = await self._repository.delete_use_cases()
        self._use_cases, self._use_cases_read_at = [], None
        return deleted

    async def share(
        self,
        now: datetime | None = None,
    ) -> ShareResult:
        """Join learned successful searches that had a use case into shared use cases."""
        now = now or datetime.now(UTC)
        await self._ensure_indexes()
        started = time.perf_counter()
        use_cases = await self._repository.load_use_cases(settings.brain_shared_max_use_cases)
        records = await self._repository.records_to_share(settings.brain_max_records)
        before = {uc.use_case_id for uc in use_cases}
        use_cases, joined, created = join_records(
            records,
            use_cases,
            now,
            join_score=settings.brain_shared_join_score,
            min_overlap=settings.brain_shared_min_overlap,
        )
        changed = [uc for uc in use_cases if uc.use_case_id not in before or uc.updated_at == now]
        await self._repository.save_use_cases(changed)
        await self._repository.mark_shared([r.search_id for r in records], now)
        self._use_cases, self._use_cases_read_at = use_cases, time.monotonic()
        result = ShareResult(
            searches_joined=len(joined),
            use_cases_created=created,
            use_cases=len(use_cases),
            visible=sum(1 for uc in use_cases if visible(uc, settings.brain_shared_min_users)),
        )
        elapsed = time.perf_counter() - started
        logger.info(f"Brain share pass in {elapsed:.1f} s: {result.model_dump()}")
        return result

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
        skill_reads = 0
        for caller, oldest in callers.items():
            records = await self._repository.records_since(caller, oldest)
            until = now + timedelta(seconds=1)
            calls = await self._repository.audit_calls(caller, oldest, until, _gateway_paths())
            learned = learn(records, calls, _chain_rule(), now)
            await self._repository.save_learned(learned)
            if settings.brain_skill_links_enabled:
                skill_reads += await self._learn_skill_reads(caller, oldest, until, calls, now)
            learned_total += learned
            still_open += sum(1 for r in records if r.outcome is None) - len(learned)
        result = LearnResult(
            callers=len(callers),
            searches_learned=len(learned_total),
            succeeded=sum(1 for r in learned_total if r.outcome == OUTCOME_SUCCEEDED),
            failed=0,
            unused=sum(1 for r in learned_total if r.outcome == OUTCOME_UNUSED),
            still_open=still_open,
            skill_reads=skill_reads,
        )
        elapsed = time.perf_counter() - started
        logger.info(f"Brain learning pass in {elapsed:.1f} s: {result.model_dump()}")
        return result

    async def _learn_skill_reads(
        self,
        caller: str,
        since: datetime,
        until: datetime,
        calls: list[Call],
        now: datetime,
    ) -> int:
        """Store the caller's closed skill reads with the tools they called after each."""
        reads = await self._repository.audit_skill_reads(caller, since, until)
        rule = _chain_rule()
        learned = [
            SkillRead(
                request_id=read.request_id,
                caller=caller,
                skill_path=read.skill_path,
                read_at=read.time,
                tools=tools,
            )
            for read, tools in reads_with_calls(
                reads, calls, rule.idle_seconds, rule.window_seconds, now
            )
        ]
        await self._repository.save_skill_reads(learned)
        return len(learned)

    async def _current_skill_links(self) -> list[SkillLinks]:
        age = (
            None
            if self._skill_links_read_at is None
            else time.monotonic() - self._skill_links_read_at
        )
        if age is None or age > settings.brain_shared_refresh_seconds:
            self._skill_links = await self._repository.all_skill_links(
                settings.brain_shared_max_use_cases
            )
            self._skill_links_read_at = time.monotonic()
        return self._skill_links

    async def _name_skills(
        self,
        entries: list[dict[str, Any]],
        user_context: dict,
    ) -> list[dict[str, Any]]:
        """Name on each entry a skill the caller can see whose steps use several of its tools."""
        links = await self._current_skill_links()
        if not links:
            return entries
        for entry in entries:
            tools = [ToolRef.model_validate(tool) for tool in entry.get("tools") or []]
            found = best_skill(tools, links, SKILL_MIN_COVER)
            if found and await visible_skill(found[0], user_context):
                entry["skill"] = found[0].rsplit("/", 1)[-1]
        return entries

    async def _search_links(
        self,
        skill_path: str,
        description: str,
        body: str,
        search_repo: Any,
    ) -> SkillLinks:
        """The skill's stored step links, made again with tool search when its text changed."""
        digest = content_hash(body)
        stored = await self._repository.skill_links(skill_path)
        if stored and stored.content_hash == digest:
            return stored
        gateway = _gateway_paths()
        steps = []
        for step in skill_steps(body, settings.brain_skill_links_max_steps):
            found = await search_repo.search(
                query=f"{description} {step}".strip(),
                entity_types=["tool"],
                max_results=SKILL_SEARCH_RESULTS,
            )
            tool = next(
                (
                    ToolRef(route=hit["server_path"], tool=hit["tool_name"])
                    for hit in found.get("tools") or []
                    if hit.get("server_path")
                    and hit.get("tool_name")
                    and hit["server_path"] not in gateway
                ),
                None,
            )
            steps.append(SkillStep(step=step, tool=tool))
        links = SkillLinks(
            skill_path=skill_path, content_hash=digest, steps=steps, created_at=datetime.now(UTC)
        )
        await self._repository.save_skill_links(links)
        self._skill_links_read_at = None
        logger.info(f"Brain linked {len(steps)} steps of {skill_path} to tools")
        return links

    async def step_tools(
        self,
        user_context: dict,
        skill_path: str,
        description: str,
        body: str,
        search_repo: Any,
        learned: bool,
    ) -> dict[str, Any]:
        """Each step of a skill with its tool, and tools used after reading it, for the caller.

        Every tool passes the caller's access checks; a step whose tool the caller
        cannot see is listed without one. ``learned`` adds tools from audited reads.
        """
        await self._ensure_indexes()
        links = await self._search_links(skill_path, description, body, search_repo)
        linked = [step.tool for step in links.steps if step.tool]
        visible = {(t.route, t.tool) for t in await visible_tools(linked, user_context)}
        steps = []
        for step in links.steps:
            item: dict[str, Any] = {"step": step.step}
            if step.tool and (step.tool.route, step.tool.tool) in visible:
                item["tool"] = step.tool.model_dump()
            steps.append(item)
        view: dict[str, Any] = {"steps": steps}
        caller = _caller(user_context)
        if learned and caller:
            await self._add_used(view, caller, skill_path, user_context)
        return view

    async def _add_used(
        self,
        view: dict[str, Any],
        caller: str,
        skill_path: str,
        user_context: dict,
    ) -> None:
        reads = await self._repository.skill_reads(skill_path, settings.brain_max_records)
        own, shared = tools_used_with(
            reads,
            caller,
            min_share=settings.brain_skill_links_min_share,
            min_users=settings.brain_shared_min_users,
            include_shared=settings.brain_shared_enabled,
        )
        own = (await visible_tools(own, user_context))[: settings.brain_max_tools]
        if own:
            view["you_used"] = [ref.model_dump() for ref in own]
        refs = [ToolRef(route=t.route, tool=t.tool) for t in shared]
        kept = {(t.route, t.tool) for t in await visible_tools(refs, user_context)}
        shared = [t for t in shared if (t.route, t.tool) in kept][: settings.brain_max_tools]
        if shared:
            view["others_used"] = [t.model_dump() for t in shared]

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
                if settings.brain_shared_enabled:
                    await self.share()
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

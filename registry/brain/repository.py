"""Storage for the brain: search records, and reads of the MCP audit records.

Only this module reads the searches collection (design, Security). It uses the
registry's MongoDB or DocumentDB client and keeps its collections inside the
brain package instead of extending the shared repository factory.
"""

import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo import ASCENDING, DESCENDING, ReturnDocument, UpdateOne
from pymongo.errors import DuplicateKeyError

from ..repositories.documentdb.client import get_collection_name, get_documentdb_client
from ..utils.path_utils import normalize_skill_path
from .constants import (
    API_ACCESS_LOG_TYPE,
    AUDIT_COLLECTION,
    LOCKS_COLLECTION,
    MCP_ACCESS_LOG_TYPE,
    OUTCOME_FAILED,
    OUTCOME_SUCCEEDED,
    SEARCHES_COLLECTION,
    SKILL_CONTENT_PATH,
    SKILL_LINKS_COLLECTION,
    SKILL_READS_COLLECTION,
    SUCCESS_STATUS,
    TOOLS_CALL_METHOD,
    USE_CASES_COLLECTION,
)
from .learning import Call
from .schemas import SearchRecord, SharedUseCase, SkillLinks, SkillRead, ToolRef
from .skills import AuditRead

logger = logging.getLogger(__name__)

SEARCH_PROJECTION: dict[str, int] = {"_id": 0}
AUDIT_PROJECTION: dict[str, int] = {
    "_id": 0,
    "timestamp": 1,
    "mcp_server.path": 1,
    "mcp_request.tool_name": 1,
}
SKILL_READ_PROJECTION: dict[str, int] = {
    "_id": 0,
    "timestamp": 1,
    "request_id": 1,
    "request.path": 1,
    "request.query_params": 1,
}
_SKILL_CONTENT = re.compile(SKILL_CONTENT_PATH)


def _as_utc(
    value: datetime,
) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _record(
    doc: dict[str, Any],
) -> SearchRecord:
    doc["created_at"] = _as_utc(doc["created_at"])
    if doc.get("learned_at") is not None:
        doc["learned_at"] = _as_utc(doc["learned_at"])
    return SearchRecord.model_validate(doc)


def _use_case(
    doc: dict[str, Any],
) -> SharedUseCase:
    doc["created_at"] = _as_utc(doc["created_at"])
    doc["updated_at"] = _as_utc(doc["updated_at"])
    return SharedUseCase.model_validate(doc)


def _call(
    doc: dict[str, Any],
) -> Call | None:
    path = (doc.get("mcp_server") or {}).get("path")
    tool = (doc.get("mcp_request") or {}).get("tool_name")
    if not path or not tool or doc.get("timestamp") is None:
        return None
    return Call(time=_as_utc(doc["timestamp"]), tool=ToolRef(route=str(path), tool=str(tool)))


def _audit_read(
    doc: dict[str, Any],
) -> AuditRead | None:
    """A SKILL.md read from an API access record; None for a companion resource read."""
    request = doc.get("request") or {}
    match = _SKILL_CONTENT.match(str(request.get("path") or ""))
    if not match or doc.get("timestamp") is None or not doc.get("request_id"):
        return None
    if "resource" in str(request.get("query_params") or ""):
        return None
    return AuditRead(
        request_id=str(doc["request_id"]),
        skill_path=normalize_skill_path(match.group(1)),
        time=_as_utc(doc["timestamp"]),
    )


def _skill_links(
    doc: dict[str, Any],
) -> SkillLinks:
    doc["created_at"] = _as_utc(doc["created_at"])
    return SkillLinks.model_validate(doc)


def _skill_read(
    doc: dict[str, Any],
) -> SkillRead:
    doc["read_at"] = _as_utc(doc["read_at"])
    return SkillRead.model_validate(doc)


class BrainRepository:
    """The brain's searches collection and its read of the audit collection."""

    async def _searches(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(SEARCHES_COLLECTION)]

    async def _use_cases(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(USE_CASES_COLLECTION)]

    async def _skill_links(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(SKILL_LINKS_COLLECTION)]

    async def _skill_reads(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(SKILL_READS_COLLECTION)]

    async def _audit(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(AUDIT_COLLECTION)]

    async def _locks(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(LOCKS_COLLECTION)]

    async def try_lock(
        self,
        name: str,
        holder: str,
        seconds: int,
        now: datetime,
    ) -> bool:
        """Take or renew a named lease unless another holder has it and it has not expired.

        One document per lock: the update matches it only when it is free (expired)
        or already this holder's. When another holder has it, the upsert tries to
        insert a second document with the same _id and the database refuses.
        """
        collection = await self._locks()
        try:
            await collection.find_one_and_update(
                {"_id": name, "$or": [{"expires_at": {"$lte": now}}, {"holder": holder}]},
                {"$set": {"holder": holder, "expires_at": now + timedelta(seconds=seconds)}},
                upsert=True,
                return_document=ReturnDocument.AFTER,
            )
        except DuplicateKeyError:
            return False
        return True

    async def release_lock(
        self,
        name: str,
        holder: str,
    ) -> None:
        """Free a lease this holder has; a lease another holder took over is left alone."""
        collection = await self._locks()
        await collection.delete_one({"_id": name, "holder": holder})

    async def ensure_indexes(
        self,
        retention_days: int,
    ) -> None:
        """Create the caller and id indexes, and expire records after the retention period."""
        collection = await self._searches()
        await collection.create_index([("caller", ASCENDING), ("created_at", DESCENDING)])
        await collection.create_index("search_id", unique=True)
        await collection.create_index(
            "created_at", expireAfterSeconds=int(timedelta(days=retention_days).total_seconds())
        )
        use_cases = await self._use_cases()
        await use_cases.create_index("use_case_id", unique=True)
        links = await self._skill_links()
        await links.create_index("skill_path", unique=True)
        reads = await self._skill_reads()
        await reads.create_index("request_id", unique=True)
        await reads.create_index([("skill_path", ASCENDING), ("read_at", DESCENDING)])
        await reads.create_index(
            "read_at", expireAfterSeconds=int(timedelta(days=retention_days).total_seconds())
        )

    async def insert(
        self,
        record: SearchRecord,
    ) -> None:
        """Store a new search record."""
        collection = await self._searches()
        await collection.insert_one(record.model_dump())

    async def learned_records(
        self,
        caller: str,
        limit: int,
    ) -> list[SearchRecord]:
        """The caller's newest learned records that led somewhere or were reported failed."""
        collection = await self._searches()
        query = {"caller": caller, "outcome": {"$in": [OUTCOME_SUCCEEDED, OUTCOME_FAILED]}}
        cursor = collection.find(query, SEARCH_PROJECTION).sort("created_at", -1).limit(limit)
        return [_record(doc) async for doc in cursor]

    async def callers_to_learn(self) -> dict[str, datetime]:
        """Each caller with unlearned records, and the time of their oldest one."""
        collection = await self._searches()
        pipeline = [
            {"$match": {"outcome": None}},
            {"$group": {"_id": "$caller", "oldest": {"$min": "$created_at"}}},
        ]
        return {doc["_id"]: _as_utc(doc["oldest"]) async for doc in collection.aggregate(pipeline)}

    async def records_since(
        self,
        caller: str,
        since: datetime,
    ) -> list[SearchRecord]:
        """Every record of the caller from ``since`` on, learned or not, oldest first."""
        collection = await self._searches()
        query = {"caller": caller, "created_at": {"$gte": since}}
        cursor = collection.find(query, SEARCH_PROJECTION).sort("created_at", 1)
        return [_record(doc) async for doc in cursor]

    async def save_learned(
        self,
        records: list[SearchRecord],
    ) -> None:
        """Write the learned fields of each record."""
        if not records:
            return
        collection = await self._searches()
        updates = [
            UpdateOne(
                {"search_id": record.search_id},
                {
                    "$set": {
                        "used": [ref.model_dump() for ref in record.used],
                        "outcome": record.outcome,
                        "learned_at": record.learned_at,
                    }
                },
            )
            for record in records
        ]
        await collection.bulk_write(updates, ordered=False)

    async def records_to_share(
        self,
        limit: int,
    ) -> list[SearchRecord]:
        """Successful searches with a use case that no share pass has joined yet, oldest first."""
        collection = await self._searches()
        query = {
            "outcome": OUTCOME_SUCCEEDED,
            "use_case_vector": {"$ne": None},
            "shared_at": None,
        }
        cursor = collection.find(query, SEARCH_PROJECTION).sort("created_at", 1).limit(limit)
        return [_record(doc) async for doc in cursor]

    async def mark_shared(
        self,
        records: list[SearchRecord],
        when: datetime,
    ) -> None:
        """Record that a share pass looked at these searches, and the use case each joined."""
        if not records:
            return
        collection = await self._searches()
        updates = [
            UpdateOne(
                {"search_id": record.search_id},
                {"$set": {"shared_at": when, "use_case_id": record.use_case_id}},
            )
            for record in records
        ]
        await collection.bulk_write(updates, ordered=False)

    async def shared_records(
        self,
        caller: str,
    ) -> list[SearchRecord]:
        """The caller's searches that a share pass has looked at."""
        collection = await self._searches()
        query = {"caller": caller, "shared_at": {"$ne": None}}
        return [_record(doc) async for doc in collection.find(query, SEARCH_PROJECTION)]

    async def use_cases_with_user(
        self,
        key: str,
    ) -> list[SharedUseCase]:
        """Every shared use case that lists this hashed caller."""
        collection = await self._use_cases()
        return [_use_case(doc) async for doc in collection.find({"users": key}, SEARCH_PROJECTION)]

    async def delete_use_cases_by_id(
        self,
        use_case_ids: list[str],
    ) -> None:
        """Delete these shared use cases."""
        if not use_case_ids:
            return
        collection = await self._use_cases()
        await collection.delete_many({"use_case_id": {"$in": use_case_ids}})

    async def load_use_cases(
        self,
        limit: int,
    ) -> list[SharedUseCase]:
        """The shared use cases, most recently updated first."""
        collection = await self._use_cases()
        cursor = collection.find({}, SEARCH_PROJECTION).sort("updated_at", -1).limit(limit)
        return [_use_case(doc) async for doc in cursor]

    async def save_use_cases(
        self,
        use_cases: list[SharedUseCase],
    ) -> None:
        """Write each use case whole, by id."""
        if not use_cases:
            return
        collection = await self._use_cases()
        updates = [
            UpdateOne({"use_case_id": uc.use_case_id}, {"$set": uc.model_dump()}, upsert=True)
            for uc in use_cases
        ]
        await collection.bulk_write(updates, ordered=False)

    async def delete_use_cases(self) -> int:
        """Delete every shared use case and mark every search unshared; returns use cases deleted."""
        use_cases = await self._use_cases()
        result = await use_cases.delete_many({})
        searches = await self._searches()
        await searches.update_many({"shared_at": {"$ne": None}}, {"$set": {"shared_at": None}})
        return int(result.deleted_count)

    async def delete_caller(
        self,
        caller: str,
    ) -> int:
        """Delete all of a caller's search records; returns how many were deleted."""
        collection = await self._searches()
        result = await collection.delete_many({"caller": caller})
        reads = await self._skill_reads()
        await reads.delete_many({"caller": caller})
        return int(result.deleted_count)

    async def skill_links(
        self,
        skill_path: str,
    ) -> SkillLinks | None:
        """A skill's stored step links, if any."""
        collection = await self._skill_links()
        doc = await collection.find_one({"skill_path": skill_path}, SEARCH_PROJECTION)
        return _skill_links(doc) if doc else None

    async def all_skill_links(
        self,
        limit: int,
    ) -> list[SkillLinks]:
        """Every skill's stored step links, newest first."""
        collection = await self._skill_links()
        cursor = collection.find({}, SEARCH_PROJECTION).sort("created_at", -1).limit(limit)
        return [_skill_links(doc) async for doc in cursor]

    async def save_skill_links(
        self,
        links: SkillLinks,
    ) -> None:
        """Store a skill's step links, replacing those of an older version of its text."""
        collection = await self._skill_links()
        await collection.update_one(
            {"skill_path": links.skill_path}, {"$set": links.model_dump()}, upsert=True
        )

    async def skill_reads(
        self,
        skill_path: str,
        limit: int,
    ) -> list[SkillRead]:
        """The newest learned reads of one skill, every caller's."""
        collection = await self._skill_reads()
        cursor = (
            collection.find({"skill_path": skill_path}, SEARCH_PROJECTION)
            .sort("read_at", -1)
            .limit(limit)
        )
        return [_skill_read(doc) async for doc in cursor]

    async def save_skill_reads(
        self,
        reads: list[SkillRead],
    ) -> None:
        """Store learned skill reads by audit request id, so a read learned twice counts once."""
        if not reads:
            return
        collection = await self._skill_reads()
        updates = [
            UpdateOne({"request_id": read.request_id}, {"$set": read.model_dump()}, upsert=True)
            for read in reads
        ]
        await collection.bulk_write(updates, ordered=False)

    async def audit_skill_reads(
        self,
        caller: str,
        since: datetime,
        until: datetime,
    ) -> list[AuditRead]:
        """The caller's successful SKILL.md reads in a period, from the API access records."""
        collection = await self._audit()
        query = {
            "log_type": API_ACCESS_LOG_TYPE,
            "identity.username": caller,
            "request.method": "GET",
            "request.path": {"$regex": SKILL_CONTENT_PATH},
            "response.status_code": 200,
            "timestamp": {"$gte": since, "$lte": until},
        }
        cursor = collection.find(query, SKILL_READ_PROJECTION).sort("timestamp", 1)
        reads = [read async for doc in cursor if (read := _audit_read(doc)) is not None]
        logger.debug(f"Audit: {len(reads)} skill reads for one caller")
        return reads

    async def audit_calls(
        self,
        caller: str,
        since: datetime,
        until: datetime,
        gateway_paths: set[str],
    ) -> list[Call]:
        """The caller's authorised tool calls in a period, the gateway's own tools left out."""
        collection = await self._audit()
        query = {
            "log_type": MCP_ACCESS_LOG_TYPE,
            "identity.username": caller,
            "mcp_request.method": TOOLS_CALL_METHOD,
            "mcp_response.status": SUCCESS_STATUS,
            "timestamp": {"$gte": since, "$lte": until},
        }
        cursor = collection.find(query, AUDIT_PROJECTION).sort("timestamp", 1)
        calls = [call async for doc in cursor if (call := _call(doc)) is not None]
        kept = [call for call in calls if call.tool.route not in gateway_paths]
        logger.debug(f"Audit: {len(calls)} tool calls for one caller, {len(kept)} to backends")
        return kept

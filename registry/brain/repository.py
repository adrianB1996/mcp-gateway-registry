"""Storage for the brain: search records, and reads of the MCP audit records.

Only this module reads the searches collection (design, Security). It uses the
registry's MongoDB or DocumentDB client and keeps its collections inside the
brain package instead of extending the shared repository factory.
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from pymongo import ASCENDING, DESCENDING, UpdateOne

from ..repositories.documentdb.client import get_collection_name, get_documentdb_client
from .constants import (
    AUDIT_COLLECTION,
    MCP_ACCESS_LOG_TYPE,
    OUTCOME_FAILED,
    OUTCOME_SUCCEEDED,
    SEARCHES_COLLECTION,
    SUCCESS_STATUS,
    TOOLS_CALL_METHOD,
)
from .learning import Call
from .schemas import SearchRecord, ToolRef

logger = logging.getLogger(__name__)

SEARCH_PROJECTION: dict[str, int] = {"_id": 0}
AUDIT_PROJECTION: dict[str, int] = {
    "_id": 0,
    "timestamp": 1,
    "mcp_server.path": 1,
    "mcp_request.tool_name": 1,
}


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


def _call(
    doc: dict[str, Any],
) -> Call | None:
    path = (doc.get("mcp_server") or {}).get("path")
    tool = (doc.get("mcp_request") or {}).get("tool_name")
    if not path or not tool or doc.get("timestamp") is None:
        return None
    return Call(time=_as_utc(doc["timestamp"]), tool=ToolRef(route=str(path), tool=str(tool)))


class BrainRepository:
    """The brain's searches collection and its read of the audit collection."""

    async def _searches(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(SEARCHES_COLLECTION)]

    async def _audit(self) -> Any:
        database = await get_documentdb_client()
        return database[get_collection_name(AUDIT_COLLECTION)]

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

    async def delete_caller(
        self,
        caller: str,
    ) -> int:
        """Delete all of a caller's search records; returns how many were deleted."""
        collection = await self._searches()
        result = await collection.delete_many({"caller": caller})
        return int(result.deleted_count)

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

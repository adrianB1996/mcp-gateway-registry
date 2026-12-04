"""Unit tests for registry/brain/repository.py against an in-memory stand-in collection."""

from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest

from registry.brain import repository as repo_module
from registry.brain.repository import BrainRepository
from registry.brain.schemas import SearchRecord, ToolRef

pytestmark = pytest.mark.unit

START = datetime(2026, 12, 4, 9, 0, 0)


class _Cursor:
    def __init__(self, docs):
        self._docs = list(docs)

    def sort(self, key, direction=1):
        self._docs.sort(key=lambda doc: _get(doc, key), reverse=direction == -1)
        return self

    def limit(self, count):
        self._docs = self._docs[:count]
        return self

    def __aiter__(self):
        self._iter = iter(self._docs)
        return self

    async def __anext__(self):
        try:
            return dict(next(self._iter))
        except StopIteration as error:
            raise StopAsyncIteration from error


def _get(doc, dotted):
    for part in dotted.split("."):
        doc = (doc or {}).get(part)
    return doc


def _matches(doc, query):
    for key, condition in query.items():
        value = _get(doc, key)
        if isinstance(condition, dict):
            if "$in" in condition and value not in condition["$in"]:
                return False
            if "$gte" in condition and value < condition["$gte"]:
                return False
            if "$lte" in condition and value > condition["$lte"]:
                return False
        elif value != condition:
            return False
    return True


class _Collection:
    def __init__(self, docs=None):
        self.docs = docs or []
        self.indexes = []

    async def create_index(self, keys, **options):
        self.indexes.append((keys, options))

    async def insert_one(self, doc):
        self.docs.append(doc)

    def find(self, query, projection=None):
        return _Cursor(doc for doc in self.docs if _matches(doc, query))

    def aggregate(self, pipeline):
        oldest = {}
        for doc in self.docs:
            if doc.get("outcome") is None:
                caller = doc["caller"]
                oldest[caller] = min(oldest.get(caller, doc["created_at"]), doc["created_at"])
        return _Cursor({"_id": c, "oldest": t} for c, t in oldest.items())

    async def bulk_write(self, updates, ordered=True):
        for update in updates:
            for doc in self.docs:
                if _matches(doc, update._filter):
                    doc.update(update._doc["$set"])

    async def delete_many(self, query):
        kept = [doc for doc in self.docs if not _matches(doc, query)]
        deleted, self.docs = len(self.docs) - len(kept), kept

        class _Result:
            deleted_count = deleted

        return _Result()


@pytest.fixture
def collections():
    searches, audit = _Collection(), _Collection()
    database = {"brain_searches_default": searches, "audit_events_default": audit}

    async def _client():
        return database

    with (
        patch.object(repo_module, "get_documentdb_client", _client),
        patch.object(repo_module, "get_collection_name", lambda base: f"{base}_default"),
    ):
        yield searches, audit


def _record(minutes, search_id, caller="alice", outcome=None):
    return SearchRecord(
        search_id=search_id,
        caller=caller,
        created_at=(START + timedelta(minutes=minutes)).replace(tzinfo=UTC),
        vector=[1.0],
        outcome=outcome,
    )


class TestSearches:
    async def test_creates_the_caller_id_and_retention_indexes(self, collections):
        searches, _ = collections

        await BrainRepository().ensure_indexes(retention_days=90)

        assert ({"expireAfterSeconds": 90 * 86400}) in [opts for _, opts in searches.indexes]

    async def test_stores_learns_and_reads_back_a_caller_s_records(self, collections):
        repository = BrainRepository()
        await repository.insert(_record(0, "s1"))
        await repository.insert(_record(1, "s2", caller="bob"))

        oldest = await repository.callers_to_learn()
        learned = _record(0, "s1").model_copy(
            update={"used": [ToolRef(route="/a", tool="x")], "outcome": "succeeded"}
        )
        await repository.save_learned([learned])
        records = await repository.learned_records("alice", limit=10)

        assert set(oldest) == {"alice", "bob"}
        assert [(r.search_id, r.used[0].tool) for r in records] == [("s1", "x")]
        assert records[0].created_at.tzinfo is not None

    async def test_deletes_only_the_caller_s_records(self, collections):
        repository = BrainRepository()
        await repository.insert(_record(0, "s1"))
        await repository.insert(_record(1, "s2", caller="bob"))

        assert await repository.delete_caller("alice") == 1
        assert [
            r.search_id for r in await repository.records_since("bob", START.replace(tzinfo=UTC))
        ] == ["s2"]


class TestAuditCalls:
    async def test_reads_the_caller_s_tool_calls_and_drops_gateway_tools(self, collections):
        _, audit = collections
        base = {
            "log_type": "mcp_server_access",
            "identity": {"username": "alice"},
            "mcp_response": {"status": "success"},
        }
        audit.docs += [
            {
                **base,
                "timestamp": START + timedelta(seconds=1),
                "mcp_server": {"path": "/ledger"},
                "mcp_request": {"method": "tools/call", "tool_name": "lock_period"},
            },
            {
                **base,
                "timestamp": START + timedelta(seconds=2),
                "mcp_server": {"path": "/airegistry-tools"},
                "mcp_request": {"method": "tools/call", "tool_name": "search_registry"},
            },
        ]

        calls = await BrainRepository().audit_calls(
            "alice", START, START + timedelta(minutes=1), {"/airegistry-tools"}
        )

        assert [(c.tool.route, c.tool.tool) for c in calls] == [("/ledger", "lock_period")]

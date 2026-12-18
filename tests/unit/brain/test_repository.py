"""Unit tests for registry/brain/repository.py against an in-memory stand-in collection."""

import re
from datetime import UTC, datetime, timedelta
from unittest.mock import patch

import pytest
from pymongo.errors import DuplicateKeyError

from registry.brain import repository as repo_module
from registry.brain.repository import BrainRepository
from registry.brain.schemas import (
    SearchRecord,
    SharedUseCase,
    SkillLinks,
    SkillRead,
    SkillStep,
    ToolRef,
)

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
        if key == "$or":
            if not any(_matches(doc, part) for part in condition):
                return False
            continue
        value = _get(doc, key)
        if isinstance(condition, dict):
            if "$in" in condition and value not in condition["$in"]:
                return False
            if "$gte" in condition and value < condition["$gte"]:
                return False
            if "$lte" in condition and value > condition["$lte"]:
                return False
            if "$ne" in condition and value == condition["$ne"]:
                return False
            if "$regex" in condition and not re.search(condition["$regex"], str(value or "")):
                return False
        elif isinstance(value, list):
            if condition not in value:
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
            found = [doc for doc in self.docs if _matches(doc, update._filter)]
            for doc in found:
                doc.update(update._doc["$set"])
            if not found and update._upsert:
                self.docs.append(dict(update._doc["$set"]))

    async def update_one(self, query, change, upsert=False):
        found = [doc for doc in self.docs if _matches(doc, query)]
        if found:
            found[0].update(change["$set"])
        elif upsert:
            self.docs.append(dict(change["$set"]))

    async def find_one(self, query, projection=None):
        found = [doc for doc in self.docs if _matches(doc, query)]
        return dict(found[0]) if found else None

    async def update_many(self, query, change):
        for doc in self.docs:
            if _matches(doc, query):
                doc.update(change["$set"])

    async def find_one_and_update(self, query, change, upsert=False, return_document=None):
        found = [doc for doc in self.docs if _matches(doc, query)]
        if found:
            found[0].update(change["$set"])
            return dict(found[0])
        if not upsert:
            return None
        if any(doc.get("_id") == query.get("_id") for doc in self.docs):
            raise DuplicateKeyError("duplicate _id")
        self.docs.append({"_id": query.get("_id"), **change["$set"]})
        return dict(self.docs[-1])

    async def delete_one(self, query):
        found = [doc for doc in self.docs if _matches(doc, query)]
        if found:
            self.docs.remove(found[0])

    async def delete_many(self, query):
        kept = [doc for doc in self.docs if not _matches(doc, query)]
        deleted, self.docs = len(self.docs) - len(kept), kept

        class _Result:
            deleted_count = deleted

        return _Result()


@pytest.fixture
def collections():
    searches, audit, use_cases = _Collection(), _Collection(), _Collection()
    database = {
        "brain_searches_default": searches,
        "audit_events_default": audit,
        "brain_use_cases_default": use_cases,
        "brain_skill_links_default": _Collection(),
        "brain_skill_reads_default": _Collection(),
        "brain_locks_default": _Collection(),
    }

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


class TestSharing:
    async def test_lists_only_unshared_successful_searches_with_a_use_case(self, collections):
        repository = BrainRepository()
        with_use_case = _record(0, "s1", outcome="succeeded").model_copy(
            update={"use_case_vector": [1.0]}
        )
        await repository.insert(with_use_case)
        await repository.insert(_record(1, "s2", outcome="succeeded"))
        await repository.insert(
            _record(2, "s3", outcome="unused").model_copy(update={"use_case_vector": [1.0]})
        )

        first = await repository.records_to_share(limit=10)
        await repository.mark_shared(first, START.replace(tzinfo=UTC))
        second = await repository.records_to_share(limit=10)

        assert [r.search_id for r in first] == ["s1"]
        assert second == []

    async def test_saves_and_reloads_use_cases_by_id(self, collections):
        repository = BrainRepository()
        when = START.replace(tzinfo=UTC)
        use_case = SharedUseCase(
            use_case_id="uc_1",
            vector=[1.0],
            users=["h1"],
            records=1,
            created_at=when,
            updated_at=when,
        )

        await repository.save_use_cases([use_case])
        await repository.save_use_cases([use_case.model_copy(update={"records": 2})])
        loaded = await repository.load_use_cases(limit=10)

        assert [(uc.use_case_id, uc.records) for uc in loaded] == [("uc_1", 2)]
        assert loaded[0].updated_at.tzinfo is not None

    async def test_deleting_use_cases_marks_searches_unshared(self, collections):
        repository = BrainRepository()
        when = START.replace(tzinfo=UTC)
        await repository.insert(
            _record(0, "s1", outcome="succeeded").model_copy(
                update={"use_case_vector": [1.0], "shared_at": when}
            )
        )
        await repository.save_use_cases(
            [SharedUseCase(use_case_id="uc_1", vector=[1.0], created_at=when, updated_at=when)]
        )

        deleted = await repository.delete_use_cases()

        assert deleted == 1
        assert await repository.load_use_cases(limit=10) == []
        assert [r.search_id for r in await repository.records_to_share(limit=10)] == ["s1"]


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


@pytest.fixture
def database():
    database = {
        name: _Collection()
        for name in (
            "brain_searches_default",
            "audit_events_default",
            "brain_use_cases_default",
            "brain_skill_links_default",
            "brain_skill_reads_default",
        )
    }

    async def _client():
        return database

    with (
        patch.object(repo_module, "get_documentdb_client", _client),
        patch.object(repo_module, "get_collection_name", lambda base: f"{base}_default"),
    ):
        yield database


class TestSkillLinks:
    async def test_links_are_replaced_by_skill_path(self, database):
        repository = BrainRepository()
        first = SkillLinks(
            skill_path="/skills/a",
            content_hash="old",
            steps=[SkillStep(step="Run a trial balance", tool=ToolRef(route="/l", tool="tb"))],
            created_at=START,
        )

        await repository.save_skill_links(first)
        await repository.save_skill_links(first.model_copy(update={"content_hash": "new"}))

        assert (await repository.skill_links("/skills/a")).content_hash == "new"
        assert len(database["brain_skill_links_default"].docs) == 1

    async def test_skill_reads_count_once_and_go_with_the_caller_s_history(self, database):
        repository = BrainRepository()
        read = SkillRead(
            request_id="q1", caller="alice", skill_path="/skills/a", read_at=START, tools=[]
        )

        await repository.save_skill_reads([read, read])
        assert [r.request_id for r in await repository.skill_reads("/skills/a", 10)] == ["q1"]

        await repository.delete_caller("alice")
        assert await repository.skill_reads("/skills/a", 10) == []

    async def test_audit_skill_reads_takes_the_caller_s_skill_md_reads_only(self, database):
        def _doc(request_id, path, user="alice", status=200):
            return {
                "log_type": "registry_api_access",
                "request_id": request_id,
                "timestamp": START,
                "identity": {"username": user},
                "request": {"method": "GET", "path": path, "query_params": {}},
                "response": {"status_code": status},
            }

        database["audit_events_default"].docs += [
            _doc("q1", "/api/skills/month-end-close/content"),
            _doc("q2", "/api/skills/month-end-close/content", user="bob"),
            _doc("q3", "/api/skills/month-end-close/content", status=404),
            _doc("q4", "/api/skills/month-end-close/tools"),
        ]

        reads = await BrainRepository().audit_skill_reads(
            "alice", START - timedelta(minutes=1), START + timedelta(minutes=1)
        )

        assert [(r.request_id, r.skill_path) for r in reads] == [("q1", "/skills/month-end-close")]


class TestPassLock:
    async def test_a_second_holder_waits_until_the_first_releases(self, collections):
        repository = BrainRepository()
        now = START.replace(tzinfo=UTC)

        first = await repository.try_lock("passes", "copy-1", 600, now)
        second = await repository.try_lock("passes", "copy-2", 600, now)
        await repository.release_lock("passes", "copy-1")
        third = await repository.try_lock("passes", "copy-2", 600, now)

        assert (first, second, third) == (True, False, True)

    async def test_an_expired_lease_can_be_taken_over(self, collections):
        repository = BrainRepository()
        now = START.replace(tzinfo=UTC)
        await repository.try_lock("passes", "copy-1", 60, now)

        taken = await repository.try_lock("passes", "copy-2", 60, now + timedelta(seconds=61))

        assert taken is True

    async def test_a_holder_renews_its_own_lease(self, collections):
        repository = BrainRepository()
        now = START.replace(tzinfo=UTC)
        await repository.try_lock("passes", "copy-1", 60, now)

        assert await repository.try_lock("passes", "copy-1", 60, now + timedelta(seconds=10))

    async def test_release_leaves_another_holder_s_lease_alone(self, collections):
        repository = BrainRepository()
        now = START.replace(tzinfo=UTC)
        await repository.try_lock("passes", "copy-1", 600, now)

        await repository.release_lock("passes", "copy-2")

        assert await repository.try_lock("passes", "copy-2", 600, now) is False


class TestSharedLinks:
    async def test_mark_shared_keeps_the_use_case_each_search_joined(self, collections):
        repository = BrainRepository()
        record = _record(0, "s1", outcome="succeeded").model_copy(
            update={"use_case_vector": [1.0], "use_case_id": "uc_1"}
        )
        await repository.insert(record.model_copy(update={"use_case_id": None}))

        await repository.mark_shared([record], START.replace(tzinfo=UTC))
        shared = await repository.shared_records("alice")

        assert [(r.search_id, r.use_case_id) for r in shared] == [("s1", "uc_1")]

    async def test_finds_and_deletes_use_cases_by_user_and_id(self, collections):
        repository = BrainRepository()
        now = START.replace(tzinfo=UTC)
        mine = SharedUseCase(
            use_case_id="uc_1",
            vector=[1.0],
            users=["k1", "k2"],
            records=2,
            created_at=now,
            updated_at=now,
        )
        other = mine.model_copy(update={"use_case_id": "uc_2", "users": ["k2"]})
        await repository.save_use_cases([mine, other])

        found = await repository.use_cases_with_user("k1")
        await repository.delete_use_cases_by_id(["uc_1"])
        left = await repository.use_cases_with_user("k2")

        assert [uc.use_case_id for uc in found] == ["uc_1"]
        assert [uc.use_case_id for uc in left] == ["uc_2"]

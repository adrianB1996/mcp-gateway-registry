"""Unit tests for registry/brain/hooks.py and the brain service's recall."""

from unittest.mock import AsyncMock, patch

import pytest

from registry.brain import hooks
from registry.brain.service import BrainService

pytestmark = pytest.mark.unit


class _Repo:
    def __init__(self):
        self.embed_query = AsyncMock(return_value=[1.0, 0.0])


@pytest.fixture
def brain_on():
    with (
        patch.object(hooks.settings, "brain_enabled", True),
        patch.object(hooks.settings, "storage_backend", "mongodb-ce"),
    ):
        yield


class TestOnSearch:
    async def test_does_nothing_when_the_brain_is_off(self):
        repo = _Repo()
        with patch.object(hooks.settings, "brain_enabled", False):
            assert await hooks.on_search({"username": "alice"}, "close the books", repo) is None
        repo.embed_query.assert_not_called()

    async def test_does_nothing_on_a_file_storage_backend(self):
        with (
            patch.object(hooks.settings, "brain_enabled", True),
            patch.object(hooks.settings, "storage_backend", "file"),
        ):
            assert await hooks.on_search({"username": "alice"}, "q", _Repo()) is None

    async def test_fails_open_when_the_brain_raises(self, brain_on):
        service = AsyncMock()
        service.record_and_recall.side_effect = RuntimeError("database down")
        with patch.object(hooks, "get_brain_service", return_value=service):
            assert await hooks.on_search({"username": "alice"}, "q", _Repo()) is None

    async def test_returns_the_brain_s_fields(self, brain_on):
        service = AsyncMock()
        service.record_and_recall.return_value = {"search_id": "srch_1", "worked_before": []}
        with patch.object(hooks, "get_brain_service", return_value=service):
            fields = await hooks.on_search({"username": "alice"}, "q", _Repo())

        assert fields == {"search_id": "srch_1", "worked_before": []}


class TestRecordAndRecall:
    async def test_learns_nothing_from_a_caller_who_names_nobody(self):
        repository = AsyncMock()
        service = BrainService(repository)

        assert await service.record_and_recall({"username": "anonymous"}, [1.0]) is None
        repository.insert.assert_not_called()

    async def test_records_the_search_and_returns_an_id_with_no_history(self):
        repository = AsyncMock()
        repository.learned_records.return_value = []
        service = BrainService(repository)

        fields = await service.record_and_recall({"username": "alice"}, [1.0])

        assert fields["search_id"].startswith("srch_")
        assert fields["worked_before"] == []
        repository.insert.assert_awaited_once()


class TestStartAndStop:
    def test_warns_and_stays_off_on_a_file_backend(self, caplog):
        service = AsyncMock()
        with (
            patch.object(hooks.settings, "brain_enabled", True),
            patch.object(hooks.settings, "storage_backend", "file"),
            patch.object(hooks, "get_brain_service", return_value=service),
        ):
            hooks.start_brain()

        assert "stays off" in caplog.text
        service.start.assert_not_called()

    async def test_starts_and_stops_learning_when_active(self, brain_on):
        service = AsyncMock()
        with patch.object(hooks, "get_brain_service", return_value=service):
            hooks.start_brain()
            await hooks.stop_brain()

        service.start.assert_called_once()
        service.stop.assert_awaited_once()


class TestLearningTimer:
    async def test_does_not_start_when_the_interval_is_zero(self):
        service = BrainService(AsyncMock())
        with patch("registry.brain.service.settings.brain_learn_interval_seconds", 0):
            service.start()

        assert service._learn_task is None

    async def test_starts_and_stops_a_background_task(self):
        service = BrainService(AsyncMock())
        with patch("registry.brain.service.settings.brain_learn_interval_seconds", 3600):
            service.start()
            assert service._learn_task is not None
            await service.stop()

        assert service._learn_task is None


class TestOnSearchUseCase:
    async def test_passes_the_use_case_vector_and_hashed_terms(self, brain_on):
        service = AsyncMock()
        service.record_and_recall.return_value = {"search_id": "srch_1", "worked_before": []}
        repo = _Repo()
        with patch.object(hooks, "get_brain_service", return_value=service):
            await hooks.on_search({"username": "alice"}, "q", repo, "Refund order 1182")

        use_case = service.record_and_recall.await_args.args[2]
        assert use_case.vector == [1.0, 0.0]
        assert len(use_case.terms) == 3
        assert repo.embed_query.await_count == 2

    async def test_a_blank_use_case_is_left_out(self, brain_on):
        service = AsyncMock()
        repo = _Repo()
        with patch.object(hooks, "get_brain_service", return_value=service):
            await hooks.on_search({"username": "alice"}, "q", repo, "  ")

        assert service.record_and_recall.await_args.args[2] is None
        assert repo.embed_query.await_count == 1

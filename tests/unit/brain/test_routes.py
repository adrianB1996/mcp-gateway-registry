"""Unit tests for the brain's admin routes: learning, sharing and the use case listing."""

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException

from registry.api import brain_routes
from registry.brain.schemas import SharedTool, SharedUseCase, ShareResult
from registry.brain.service import BrainBusyError

pytestmark = pytest.mark.unit

ADMIN = {"username": "admin", "is_admin": True}
USER = {"username": "alice", "is_admin": False}
WHEN = datetime(2026, 12, 10, 12, 0, 0, tzinfo=UTC)


def _service():
    service = MagicMock()
    service.share = AsyncMock(
        return_value=ShareResult(searches_joined=3, use_cases_created=1, use_cases=1, visible=1)
    )
    service.delete_use_cases = AsyncMock(return_value=2)
    service.use_cases = AsyncMock(
        return_value=[
            SharedUseCase(
                use_case_id="uc_1",
                vector=[1.0],
                users=["h1", "h2", "h3"],
                records=4,
                tools=[SharedTool(route="/iam", tool="provision", users=["h1", "h2"], records=3)],
                created_at=WHEN,
                updated_at=WHEN,
            )
        ]
    )
    return service


@pytest.fixture
def service():
    mock = _service()
    with (
        patch.object(brain_routes, "get_brain_service", return_value=mock),
        patch.object(brain_routes, "set_audit_action"),
        patch.object(brain_routes.settings, "brain_shared_enabled", True),
        patch.object(brain_routes.settings, "brain_shared_min_users", 3),
    ):
        yield mock


class TestShareRoute:
    async def test_admin_runs_a_share_pass(self, service):
        result = await brain_routes.run_share(MagicMock(), ADMIN)

        assert result.searches_joined == 3
        service.share.assert_awaited_once()

    async def test_non_admin_is_refused(self, service):
        with pytest.raises(HTTPException) as error:
            await brain_routes.run_share(MagicMock(), USER)

        assert error.value.status_code == 403
        service.share.assert_not_awaited()

    async def test_is_not_found_when_sharing_is_off(self, service):
        with (
            patch.object(brain_routes.settings, "brain_shared_enabled", False),
            pytest.raises(HTTPException) as error,
        ):
            await brain_routes.run_share(MagicMock(), ADMIN)

        assert error.value.status_code == 404


class TestUseCaseListing:
    async def test_lists_counts_without_caller_hashes(self, service):
        listing = await brain_routes.list_use_cases(ADMIN)

        assert listing[0].users == 3
        assert listing[0].visible is True
        assert listing[0].tools[0].users == 2
        assert "h1" not in listing[0].model_dump_json()

    async def test_non_admin_is_refused(self, service):
        with pytest.raises(HTTPException) as error:
            await brain_routes.list_use_cases(USER)

        assert error.value.status_code == 403


class TestDeleteUseCases:
    async def test_admin_deletes_every_use_case(self, service):
        result = await brain_routes.delete_use_cases(MagicMock(), ADMIN)

        assert result.deleted == 2

    async def test_non_admin_is_refused(self, service):
        with pytest.raises(HTTPException) as error:
            await brain_routes.delete_use_cases(MagicMock(), USER)

        assert error.value.status_code == 403
        service.delete_use_cases.assert_not_awaited()


class TestBusy:
    async def test_a_deletion_that_cannot_get_the_pass_lock_returns_503(self, service):
        service.delete_history = AsyncMock(side_effect=BrainBusyError("busy"))

        with pytest.raises(HTTPException) as error:
            await brain_routes.delete_my_history(MagicMock(), USER)

        assert error.value.status_code == 503
        assert "Retry-After" in error.value.headers

    async def test_an_admin_reset_during_a_pass_returns_503(self, service):
        service.delete_use_cases = AsyncMock(side_effect=BrainBusyError("busy"))

        with pytest.raises(HTTPException) as error:
            await brain_routes.delete_use_cases(MagicMock(), ADMIN)

        assert error.value.status_code == 503

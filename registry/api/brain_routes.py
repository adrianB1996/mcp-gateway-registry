"""Routes for the brain's memory, registered only when BRAIN_ENABLED is true."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from ..audit import set_audit_action
from ..auth.dependencies import nginx_proxied_auth
from ..brain.schemas import LearnResult, ShareResult
from ..brain.service import BrainBusyError, get_brain_service
from ..brain.shared import visible
from ..core.config import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/brain", tags=["Brain"])


class DeleteHistoryResponse(BaseModel):
    """How many of the caller's search records were deleted."""

    deleted: int = Field(..., ge=0)

    model_config = {"json_schema_extra": {"example": {"deleted": 42}}}


class UseCaseTool(BaseModel):
    """A tool in a shared use case and how many distinct callers used it."""

    route: str
    tool: str
    users: int = Field(..., ge=0)
    searches: int = Field(..., ge=0)


class UseCaseSummary(BaseModel):
    """A shared use case as the admin listing shows it: counts only, never who searched."""

    use_case_id: str
    users: int = Field(..., ge=0)
    searches: int = Field(..., ge=0)
    visible: bool = Field(..., description="Enough distinct callers joined for others to see it")
    tools: list[UseCaseTool]
    updated_at: str


def _require_admin(
    user_context: dict,
) -> None:
    if not user_context.get("is_admin", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")


def _require_shared() -> None:
    if not settings.brain_shared_enabled:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Shared use cases are off"
        )


def _busy(
    error: BrainBusyError,
) -> HTTPException:
    """503 with a retry hint, for a deletion that could not get the pass lock in time."""
    logger.warning(f"Brain: {error}")
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=str(error),
        headers={"Retry-After": str(int(settings.brain_delete_wait_seconds) or 1)},
    )


@router.post(
    "/learn",
    response_model=LearnResult,
    summary="Run a learning pass now (admin only)",
)
async def run_learning(
    http_request: Request,
    user_context: Annotated[dict, Depends(nginx_proxied_auth)],
) -> LearnResult:
    """Match every caller's audited tool calls to their searches whose chains have closed.

    Learning also runs on a timer unless BRAIN_LEARN_INTERVAL_SECONDS is 0; the eval
    turns the timer off and calls this between the tuning and hidden halves.
    """
    _require_admin(user_context)
    set_audit_action(http_request, "brain_learn", "brain", description="Brain learning pass")
    return await get_brain_service().learn()


@router.post(
    "/share",
    response_model=ShareResult,
    summary="Run a share pass now (admin only)",
)
async def run_share(
    http_request: Request,
    user_context: Annotated[dict, Depends(nginx_proxied_auth)],
) -> ShareResult:
    """Join learned successful searches that had a use case into shared use cases.

    Runs after each timed learning pass when BRAIN_SHARED_ENABLED is true; the eval
    turns the timer off and calls this after POST /api/brain/learn.
    """
    _require_admin(user_context)
    _require_shared()
    set_audit_action(http_request, "brain_share", "brain", description="Brain share pass")
    return await get_brain_service().share()


@router.get(
    "/use-cases",
    response_model=list[UseCaseSummary],
    summary="List shared use cases with their counts (admin only)",
)
async def list_use_cases(
    user_context: Annotated[dict, Depends(nginx_proxied_auth)],
) -> list[UseCaseSummary]:
    """Each shared use case with its distinct callers, searches and tools; never who searched."""
    _require_admin(user_context)
    _require_shared()
    use_cases = await get_brain_service().use_cases()
    return [
        UseCaseSummary(
            use_case_id=uc.use_case_id,
            users=len(uc.users),
            searches=uc.records,
            visible=visible(uc, settings.brain_shared_min_users),
            tools=[
                UseCaseTool(route=t.route, tool=t.tool, users=len(t.users), searches=t.records)
                for t in uc.tools
            ],
            updated_at=uc.updated_at.isoformat(),
        )
        for uc in use_cases
    ]


@router.delete(
    "/searches",
    response_model=DeleteHistoryResponse,
    summary="Delete your own search history",
)
async def delete_my_history(
    http_request: Request,
    user_context: Annotated[dict, Depends(nginx_proxied_auth)],
) -> DeleteHistoryResponse:
    """Delete every search record the brain keeps for the caller, and with it their memory."""
    set_audit_action(http_request, "brain_delete", "brain", description="Delete own search history")
    try:
        deleted = await get_brain_service().delete_history(user_context)
    except BrainBusyError as error:
        raise _busy(error) from error
    logger.info(f"Brain: deleted {deleted} search records at the caller's request")
    return DeleteHistoryResponse(deleted=deleted)


@router.delete(
    "/use-cases",
    response_model=DeleteHistoryResponse,
    summary="Delete every shared use case (admin only)",
)
async def delete_use_cases(
    http_request: Request,
    user_context: Annotated[dict, Depends(nginx_proxied_auth)],
) -> DeleteHistoryResponse:
    """Delete every shared use case; the next share pass rebuilds them from the searches kept.

    The eval resets sharing between runs with this; it also lets an admin clear use
    cases after a poisoning attempt.
    """
    _require_admin(user_context)
    _require_shared()
    set_audit_action(
        http_request, "brain_delete_use_cases", "brain", description="Delete shared use cases"
    )
    try:
        deleted = await get_brain_service().delete_use_cases()
    except BrainBusyError as error:
        raise _busy(error) from error
    logger.info(f"Brain: deleted {deleted} shared use cases at an admin's request")
    return DeleteHistoryResponse(deleted=deleted)

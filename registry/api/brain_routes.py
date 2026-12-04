"""Routes for the brain's personal memory, registered only when BRAIN_ENABLED is true."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field

from ..audit import set_audit_action
from ..auth.dependencies import nginx_proxied_auth
from ..brain.schemas import LearnResult
from ..brain.service import get_brain_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/brain", tags=["Brain"])


class DeleteHistoryResponse(BaseModel):
    """How many of the caller's search records were deleted."""

    deleted: int = Field(..., ge=0)

    model_config = {"json_schema_extra": {"example": {"deleted": 42}}}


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
    if not user_context.get("is_admin", False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    set_audit_action(http_request, "brain_learn", "brain", description="Brain learning pass")
    return await get_brain_service().learn()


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
    deleted = await get_brain_service().delete_history(user_context)
    logger.info(f"Brain: deleted {deleted} search records at the caller's request")
    return DeleteHistoryResponse(deleted=deleted)

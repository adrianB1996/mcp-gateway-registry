"""Pydantic models for the brain's records and responses."""

from datetime import datetime

from pydantic import BaseModel, Field


class ToolRef(BaseModel):
    """A tool on a server, as an agent calls it through the gateway."""

    route: str = Field(..., min_length=1, description="Server path, such as /ledger")
    tool: str = Field(..., min_length=1, description="Tool name on that server")

    model_config = {"json_schema_extra": {"example": {"route": "/ledger", "tool": "lock_period"}}}


class SearchRecord(BaseModel):
    """One search by one caller, and what the caller used after it."""

    search_id: str
    caller: str
    created_at: datetime
    vector: list[float]
    used: list[ToolRef] = Field(default_factory=list)
    outcome: str | None = Field(default=None, description="succeeded, failed or unused")
    learned_at: datetime | None = None


class WorkedBefore(BaseModel):
    """Tools the caller used before for searches like this one."""

    scope: str = Field(..., description="Always 'you': only the caller's own history")
    tools: list[ToolRef]
    succeeded: int = Field(..., ge=0, description="Similar past searches that led to these tools")
    failed: int = Field(..., ge=0, description="Similar past searches the caller repeated")
    last_used: str = Field(..., description="Date of the latest of those searches, YYYY-MM-DD")

    model_config = {
        "json_schema_extra": {
            "example": {
                "scope": "you",
                "tools": [
                    {"route": "/ledger", "tool": "trial_balance"},
                    {"route": "/ledger", "tool": "lock_period"},
                ],
                "succeeded": 2,
                "failed": 0,
                "last_used": "2026-12-04",
            }
        }
    }


class LearnResult(BaseModel):
    """What one learning pass did."""

    callers: int = Field(..., ge=0)
    searches_learned: int = Field(..., ge=0)
    succeeded: int = Field(..., ge=0)
    failed: int = Field(..., ge=0)
    unused: int = Field(..., ge=0)
    still_open: int = Field(..., ge=0, description="Searches whose window has not closed yet")

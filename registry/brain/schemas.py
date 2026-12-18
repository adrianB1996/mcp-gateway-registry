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
    use_case_vector: list[float] | None = Field(
        default=None, description="Vector of the agent's use case, when the search had one"
    )
    use_case_terms: list[str] = Field(
        default_factory=list, description="The use case's words and ids, each hashed"
    )
    used: list[ToolRef] = Field(default_factory=list)
    outcome: str | None = Field(default=None, description="succeeded, failed or unused")
    learned_at: datetime | None = None
    shared_at: datetime | None = Field(
        default=None, description="When a share pass joined this search to a shared use case"
    )
    use_case_id: str | None = Field(
        default=None, description="The shared use case a share pass joined this search to"
    )


class UseCase(BaseModel):
    """The agent's summary of what the user is trying to do, as the brain keeps it."""

    vector: list[float] = Field(..., min_length=1)
    terms: list[str] = Field(default_factory=list, description="Hashed words and ids")


class WorkedBefore(BaseModel):
    """Tools that worked before for searches like this one."""

    scope: str = Field(
        ..., description="'you' for the caller's own history, 'shared' for a shared use case"
    )
    use_case_id: str | None = Field(default=None, description="Shared use case id; shared only")
    users: int | None = Field(
        default=None, ge=0, description="Distinct callers who joined the use case; shared only"
    )
    tools: list[ToolRef]
    skill: str | None = Field(
        default=None,
        description="A skill whose steps use several of these tools, when skill links are on",
    )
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
    skill_reads: int = Field(
        default=0, ge=0, description="Skill reads learned, when skill links are on"
    )
    skipped: bool = Field(
        default=False, description="True when another registry process held the pass lock"
    )


class SharedTool(BaseModel):
    """A tool in a shared use case, with how many of its searches and callers used it."""

    route: str
    tool: str
    users: list[str] = Field(default_factory=list, description="Hashed callers who used it")
    records: int = Field(default=0, ge=0, description="Joined searches that used it")
    position_sum: float = Field(default=0.0, ge=0.0, description="Sum of its step positions")


class SharedUseCase(BaseModel):
    """A goal pooled across callers: searches that read alike and used overlapping tools."""

    use_case_id: str
    vector: list[float] = Field(..., min_length=1, description="Mean of its use cases' vectors")
    terms: dict[str, int] = Field(default_factory=dict, description="Hashed term counts")
    users: list[str] = Field(default_factory=list, description="Hashed callers who joined it")
    records: int = Field(default=0, ge=0, description="Searches joined to it")
    tools: list[SharedTool] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class ShareResult(BaseModel):
    """What one share pass did."""

    searches_joined: int = Field(..., ge=0)
    use_cases_created: int = Field(..., ge=0)
    use_cases: int = Field(..., ge=0, description="Use cases held after the pass")
    visible: int = Field(..., ge=0, description="Use cases with at least the minimum callers")
    skipped: bool = Field(
        default=False, description="True when another registry process held the pass lock"
    )
    batches: int = Field(default=0, ge=0, description="Batches of waiting searches joined")
    more_waiting: bool = Field(
        default=False, description="True when the pass stopped with searches still waiting"
    )


class SkillStep(BaseModel):
    """One step of a skill and the tool the registry's search ranked first for it."""

    step: str
    tool: ToolRef | None = None


class SkillLinks(BaseModel):
    """A skill's steps linked to tools by search, for one version of its text."""

    skill_path: str
    content_hash: str
    steps: list[SkillStep] = Field(default_factory=list)
    created_at: datetime


class SkillRead(BaseModel):
    """One audited read of a skill's SKILL.md and the tools the caller called after it."""

    request_id: str
    caller: str
    skill_path: str
    read_at: datetime
    tools: list[ToolRef] = Field(default_factory=list)


class SharedSkillTool(BaseModel):
    """A tool other callers used after reading a skill."""

    route: str
    tool: str
    users: int = Field(..., ge=0, description="Distinct other callers who used it")

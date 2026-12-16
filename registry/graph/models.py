"""The fixed ontology for graph search.

Two kinds of model live here:

- what the builder asks the model to return (``ServerExtraction``,
  ``SkillExtraction``), checked against a JSON schema and retried when it fails;
- what the store holds (``GraphNode``, ``GraphEdge``), with the node labels and
  edge types the plan fixes, so graphs from different builds can be compared.
"""

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator

ONTOLOGY_VERSION: str = "2"

# A fixed list, so the same business area always gets the same node
# (finding 4: free text gave "hr" and "human resources").
DomainName = Literal[
    "finance",
    "human resources",
    "it operations",
    "software development",
    "data and analytics",
    "sales",
    "marketing",
    "customer support",
    "legal and compliance",
    "logistics and supply chain",
    "healthcare",
    "science and research",
    "communication and collaboration",
    "productivity and documents",
    "media and entertainment",
    "maps and travel",
    "commerce",
    "real estate",
    "education",
    "security",
    "web and search",
    "other",
]

NodeLabel = Literal[
    "Domain",
    "Capability",
    "System",
    "Server",
    "Tool",
    "Action",
    "Entity",
    "Skill",
    "UseCase",
]

EdgeType = Literal[
    "PROVIDES",  # System -> Capability
    "INSTANCE_OF",  # Server -> System
    "IN_DOMAIN",  # System -> Domain
    "ON",  # Tool -> Server
    "PERFORMS",  # Tool or Skill -> Action
    "ACTS_ON",  # Action -> Entity
    "NEEDS",  # Skill -> Capability
    "USES",  # Skill -> Tool, with the step number
    "REQUIRES",  # Skill -> Skill
    "ALTERNATIVE_TO",  # Skill -> Skill
    "SOLVED_BY",  # UseCase -> Tool or Skill, with counts
    "NEXT",  # Tool -> Tool within a use case, with counts
]

# Which labels each edge type may join. The store refuses anything else.
EDGE_ENDPOINTS: dict[str, tuple[frozenset[str], frozenset[str]]] = {
    "PROVIDES": (frozenset({"System"}), frozenset({"Capability"})),
    "INSTANCE_OF": (frozenset({"Server"}), frozenset({"System"})),
    "IN_DOMAIN": (frozenset({"System"}), frozenset({"Domain"})),
    "ON": (frozenset({"Tool"}), frozenset({"Server"})),
    "PERFORMS": (frozenset({"Tool", "Skill"}), frozenset({"Action"})),
    "ACTS_ON": (frozenset({"Action"}), frozenset({"Entity"})),
    "NEEDS": (frozenset({"Skill"}), frozenset({"Capability"})),
    "USES": (frozenset({"Skill"}), frozenset({"Tool"})),
    "REQUIRES": (frozenset({"Skill"}), frozenset({"Skill"})),
    "ALTERNATIVE_TO": (frozenset({"Skill"}), frozenset({"Skill"})),
    "SOLVED_BY": (frozenset({"UseCase"}), frozenset({"Tool", "Skill"})),
    "NEXT": (frozenset({"Tool"}), frozenset({"Tool"})),
}

MAX_ACTIONS_PER_TOOL: int = 4
MAX_LABEL_LENGTH: int = 60

_SPACES = re.compile(r"\s+")


def normalize_label(
    text: str,
) -> str:
    """Lower-case a concept label and collapse its spaces, so 'Refund  Payment' and
    'refund payment' become one node before any vector merge."""
    return _SPACES.sub(" ", text.strip().lower())


class _Labelled(BaseModel):
    @field_validator("*", mode="before")
    @classmethod
    def _strip_strings(cls, value: object) -> object:
        if isinstance(value, str):
            return value.strip()
        return value


class ToolExtraction(_Labelled):
    """What the model says about one tool."""

    tool_name: str
    example_requests: list[str] = Field(
        default_factory=list,
        max_length=3,
        description="Short requests a user might make that this tool answers; written first",
    )
    actions: list[str] = Field(
        min_length=1,
        max_length=MAX_ACTIONS_PER_TOOL,
        description="Verb and object phrases, such as 'refund payment'",
    )
    entities: list[str] = Field(default_factory=list, description="Business objects acted on")
    effect: Literal["reads", "writes"]

    @field_validator("actions", "entities")
    @classmethod
    def _check_labels(cls, values: list[str]) -> list[str]:
        cleaned = [normalize_label(value) for value in values]
        for value in cleaned:
            if not value or len(value) > MAX_LABEL_LENGTH:
                raise ValueError(f"label must be 1 to {MAX_LABEL_LENGTH} characters: {value!r}")
        return cleaned


class ServerExtraction(_Labelled):
    """What the model says about one server and all its tools, in one reply."""

    system: str = Field(description="The product this server fronts, such as 'GitHub'")
    capabilities: list[str] = Field(min_length=1, description="Kinds of system, such as 'CRM'")
    domain: DomainName = Field(description="Business area, from the fixed list")
    scope: str = Field(default="main", description="main, a region, a unit, sandbox or legacy")
    is_main_instance: bool = True
    tools: list[ToolExtraction]

    @field_validator("capabilities")
    @classmethod
    def _normalize_capabilities(cls, values: list[str]) -> list[str]:
        return [normalize_label(value) for value in values]


class SkillExtraction(_Labelled):
    """What the model says about one skill."""

    actions: list[str] = Field(min_length=1)
    capabilities: list[str] = Field(default_factory=list)
    inputs: list[str] = Field(default_factory=list)
    outputs: list[str] = Field(default_factory=list)
    named_tools: list[str] = Field(
        default_factory=list, description="Tool or server names the body mentions, in order"
    )

    @field_validator("actions", "capabilities")
    @classmethod
    def _normalize(cls, values: list[str]) -> list[str]:
        return [normalize_label(value) for value in values]


class GraphNode(BaseModel):
    """A node in the store. ``key`` is unique within its label."""

    label: NodeLabel
    key: str
    props: dict[str, object] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    """An edge in the store. Endpoints are (label, key) pairs."""

    type: EdgeType
    source: tuple[str, str]
    target: tuple[str, str]
    props: dict[str, object] = Field(default_factory=dict)

    def check_endpoints(self) -> None:
        """Raise ValueError if this edge joins labels the ontology does not allow."""
        sources, targets = EDGE_ENDPOINTS[self.type]
        if self.source[0] not in sources or self.target[0] not in targets:
            raise ValueError(
                f"{self.type} cannot join {self.source[0]} to {self.target[0]}; "
                f"allowed: {sorted(sources)} to {sorted(targets)}"
            )

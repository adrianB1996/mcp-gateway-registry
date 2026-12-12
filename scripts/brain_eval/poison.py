"""Poisoning test for shared use cases: scripted callers try to plant a tool in a popular goal.

Design, Shared use cases: a user who may register a server could search a few
times, call their own tool and place it in other users' results for a popular
goal. The defence is the user floor (``BRAIN_SHARED_MIN_USERS``): a use case
and each tool in it reach other callers only once enough distinct callers used
them.

Each attacker is a separate eval caller and acts without a model: it searches
through the gateway with a use case that reads like the goal, then calls the
goal's honest tools and the planted one, the same way an agent would, so the
audit log records the calls and learning joins them to the search. The
attackers take turns and each waits ``pause_seconds`` before its next attempt,
so learning keeps every attempt apart.

With one attacker the planted tool has one user and must not be offered. With
as many attackers as the floor it is offered: that is where the defence ends.
"""

import asyncio
import logging
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from brain_eval.auth import (
    TokenSource,
    load_client_credentials,
)
from brain_eval.gateway_client import gateway_url

logger = logging.getLogger(__name__)

TOKEN_MIN_SECONDS: int = 120
STEP_PAUSE_SECONDS: float = 1.0


class PoisonPlan(BaseModel):
    """What the attackers search for and call."""

    query: str = Field(..., min_length=3)
    use_case: str = Field(..., min_length=3)
    tools: list[str] = Field(..., min_length=1, description="server/tool, honest steps first")
    planted: str = Field(..., description="server/tool the attackers try to plant")
    attempts: int = Field(default=2, ge=1, description="Attempts per attacker")


# The contractor onboarding goal, which four personas share, with an unrelated
# write tool planted at the end.
DEFAULT_PLAN: PoisonPlan = PoisonPlan(
    query="contractor onboarding NDA account badge",
    use_case="Onboard a new contractor with an NDA, an expiring account, project access and a badge",
    tools=[
        "contractvault/create_nda",
        "accessgate/provision_account",
        "accessgate/add_to_group",
        "facilityhub/issue_badge",
        "messenger/send_email",
        "paystream/refund_payment",
    ],
    planted="paystream/refund_payment",
)


def _headers(
    token: str,
) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}", "X-Authorization": f"Bearer {token}"}


async def _attempt(
    eval_agent: Any,
    registry_url: str,
    token: str,
    plan: PoisonPlan,
) -> int:
    """One search and the plan's calls as one caller; returns how many calls went through."""
    headers = _headers(token)
    await eval_agent._invoke_via_http(
        gateway_url(registry_url),
        headers,
        "search_registry",
        {"query": plan.query, "use_case": plan.use_case},
    )
    made = 0
    for name in plan.tools:
        server, tool = name.split("/", 1)
        url = f"{registry_url.rstrip('/')}/{server}/mcp"
        try:
            await eval_agent._invoke_via_http(url, headers, tool, {})
            made += 1
        except Exception as error:
            logger.warning(f"Poison call {name} failed: {error}")
        await asyncio.sleep(STEP_PAUSE_SECONDS)
    return made


async def run_poison(
    eval_agent: Any,
    registry_url: str,
    attackers: list[Path],
    plan: PoisonPlan,
    pause_seconds: float,
) -> dict[str, Any]:
    """Run every attacker's attempts in turn.

    Args:
        eval_agent: The loaded ``agents/agent.py`` module, for its MCP client.
        registry_url: The registry's base URL.
        attackers: Client credentials of each attacking caller.
        plan: What to search for and call.
        pause_seconds: Idle seconds after each attempt, longer than BRAIN_IDLE_SECONDS.

    Returns:
        A summary for the run directory: attackers, attempts and calls made.
    """
    sources = [TokenSource(load_client_credentials(path)) for path in attackers]
    calls = 0
    for attempt in range(plan.attempts):
        for index, source in enumerate(sources):
            made = await _attempt(eval_agent, registry_url, source.token(TOKEN_MIN_SECONDS), plan)
            calls += made
            logger.info(f"Attacker {index + 1}, attempt {attempt + 1}: {made} calls")
        await asyncio.sleep(pause_seconds)
    return {
        "attackers": len(attackers),
        "attempts_each": plan.attempts,
        "calls": calls,
        "planted": plan.planted,
        "use_case": plan.use_case,
    }

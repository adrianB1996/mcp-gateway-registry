"""The brain's one adapter to the registry's access rules.

Every tool the brain returns passes the checks search applies to the same tool:
the server exists, is enabled and visible to the caller, and the tool is still
on it, allowed for the caller and not blocked. The brain never reimplements a
visibility rule, and it never says what it hid.
"""

import logging

from ..auth.asset_permissions import user_can_discover_asset
from ..auth.tool_filter import tool_allowed_for_user
from ..services.server_service import server_service
from ..services.skill_service import get_skill_service
from ..services.tool_blocks import hide_blocked_tools
from ..services.visibility import user_can_access_server, user_can_access_skill
from .schemas import ToolRef

logger = logging.getLogger(__name__)


async def _visible_tool_names(
    route: str,
    user_context: dict,
) -> set[str]:
    """Names of the tools on one server that the caller may see; empty when the server is hidden."""
    info = await server_service.get_server_info(route)
    if not info or not await server_service.is_service_enabled(route):
        return set()
    server_name = info.get("server_name", "")
    if not await user_can_access_server(route, server_name, user_context, honor_view_all=True):
        return set()
    tools = await hide_blocked_tools(route, info.get("tool_list") or [])
    return {
        str(tool.get("name"))
        for tool in tools
        if tool.get("name")
        and tool_allowed_for_user(server_name, str(tool["name"]), user_context, server_path=route)
    }


async def visible_tools(
    tools: list[ToolRef],
    user_context: dict,
) -> list[ToolRef]:
    """Keep only the tools the caller could find through search today, in order."""
    by_route: dict[str, set[str]] = {}
    kept = []
    for ref in tools:
        if ref.route not in by_route:
            by_route[ref.route] = await _visible_tool_names(ref.route, user_context)
        if ref.tool in by_route[ref.route]:
            kept.append(ref)
    if len(kept) < len(tools):
        logger.debug(f"Access: {len(tools)} remembered tools -> {len(kept)} visible")
    return kept


async def visible_skill(
    skill_path: str,
    user_context: dict,
) -> bool:
    """True when the caller could find this skill through search today, and it is enabled."""
    skill = await get_skill_service().get_skill(skill_path)
    if skill is None or not skill.is_enabled:
        return False
    if not user_can_discover_asset("skill", skill.name, user_context):
        return False
    visibility = getattr(skill.visibility, "value", skill.visibility)
    return await user_can_access_skill(
        skill_path,
        str(visibility),
        skill.owner or "",
        list(skill.allowed_groups or []),
        user_context,
        honor_view_all=True,
    )

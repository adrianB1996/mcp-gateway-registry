"""The brain's entry points for the rest of the registry. All are no-ops when it is off."""

import logging
from typing import Any

from ..core.config import MONGODB_BACKENDS, settings
from .memory import use_case_terms
from .schemas import UseCase
from .service import get_brain_service

logger = logging.getLogger(__name__)


def brain_active() -> bool:
    """True when the brain is on and the storage backend can hold its records."""
    return settings.brain_enabled and settings.storage_backend in MONGODB_BACKENDS


async def _use_case(
    text: str | None,
    embed: Any,
) -> UseCase | None:
    text = (text or "").strip()
    if not text:
        return None
    vector = await embed(text)
    return UseCase(vector=vector, terms=use_case_terms(text)) if vector else None


async def on_search(
    user_context: dict,
    query: str,
    search_repo: Any,
    use_case: str | None = None,
) -> dict[str, Any] | None:
    """Record a search and return the fields the brain adds to its response.

    Fails open: if anything goes wrong, search answers without the brain's
    fields, because discovery is not an authorization decision.

    Args:
        user_context: The caller, from the request's auth.
        query: The search query.
        search_repo: The search repository, whose model embeds the texts.
        use_case: The agent's one-sentence summary of what the user is trying
            to do, if it gave one. Only its vector and hashed words are kept.

    Returns:
        ``search_id`` and ``worked_before``, or None when the brain is off, the
        caller names nobody, or the query could not be embedded.
    """
    if not brain_active() or not query:
        return None
    embed = getattr(search_repo, "embed_query", None)
    if embed is None:
        return None
    try:
        vector = await embed(query)
        if vector is None:
            return None
        summary = await _use_case(use_case, embed)
        return await get_brain_service().record_and_recall(user_context, vector, summary)
    except Exception:
        logger.exception("Brain failed during search; answering without worked_before")
        return None


def skill_links_active() -> bool:
    """True when skill step tools are on and the storage backend can hold the links."""
    return settings.brain_skill_links_enabled and settings.storage_backend in MONGODB_BACKENDS


async def on_skill_read(
    user_context: dict,
    skill_path: str,
    description: str | None,
    content: str,
) -> dict[str, Any]:
    """The fields skill links add to a SKILL.md read: ``step_tools``, or nothing.

    Fails open like on_search: a failure returns the skill without the field.

    Args:
        user_context: The caller, from the request's auth.
        skill_path: The skill's normalised path, such as /skills/month-end-close.
        description: The skill's description, searched with each step.
        content: The SKILL.md text the caller is reading.
    """
    if not skill_links_active() or not content.strip():
        return {}
    try:
        from ..repositories.factory import get_search_repository

        view = await get_brain_service().step_tools(
            user_context,
            skill_path,
            description or "",
            content,
            get_search_repository(),
            learned=brain_active(),
        )
    except Exception:
        logger.exception("Skill links failed; returning the skill without step_tools")
        return {}
    return {"step_tools": view} if view.get("steps") else {}


def start_brain() -> None:
    """Start background learning at application start, when the brain is active."""
    if settings.brain_enabled and not brain_active():
        logger.warning(
            f"BRAIN_ENABLED is true but storage backend '{settings.storage_backend}' cannot "
            "hold the brain's records; the brain stays off"
        )
    if brain_active():
        get_brain_service().start()


async def stop_brain() -> None:
    """Stop background learning at application shutdown."""
    if brain_active():
        await get_brain_service().stop()

"""The brain's entry points for the rest of the registry. All are no-ops when it is off."""

import logging
from typing import Any

from ..core.config import MONGODB_BACKENDS, settings
from .service import get_brain_service

logger = logging.getLogger(__name__)


def brain_active() -> bool:
    """True when the brain is on and the storage backend can hold its records."""
    return settings.brain_enabled and settings.storage_backend in MONGODB_BACKENDS


async def on_search(
    user_context: dict,
    query: str,
    search_repo: Any,
) -> dict[str, Any] | None:
    """Record a search and return the fields the brain adds to its response.

    Fails open: if anything goes wrong, search answers without the brain's
    fields, because discovery is not an authorization decision.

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
        return await get_brain_service().record_and_recall(user_context, vector)
    except Exception:
        logger.exception("Brain failed during search; answering without worked_before")
        return None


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

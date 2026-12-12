"""Perfect outcome feedback for the brain's memory, for the eval's ceiling test only.

Memory records every tool a caller called after a search, right or wrong
(finding 45). The ceiling test asks how much memory could gain if the gateway
knew which tasks went right: after each learning pass, the searches a caller
made during a task the scorer marked wrong are set to ``failed``, which memory
already leaves out of what it recalls. No real gateway knows this; a real
signal can only do worse, so the result is an upper bound.

This writes to the registry's database directly and belongs only to the eval.
It needs ``MONGODB_CONNECTION_STRING``, or ``DOCUMENTDB_USERNAME`` and
``DOCUMENTDB_PASSWORD`` for a MongoDB on localhost, as the eval's stack runs it.
"""

import logging
import os
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import quote_plus

from pydantic import BaseModel

logger = logging.getLogger(__name__)

DEFAULT_MARGIN_SECONDS: float = 2.0
DEFAULT_METRIC: str = "clean_completed"
DEFAULT_DATABASE: str = "mcp_registry"
DEFAULT_NAMESPACE: str = "default"
DEFAULT_PORT: str = "27017"
SEARCHES_COLLECTION: str = "brain_searches"
OUTCOME_SUCCEEDED: str = "succeeded"
OUTCOME_FAILED: str = "failed"
# Keycloak names a client's service account "service-account-<client id>",
# and the brain records searches under that username.
SERVICE_ACCOUNT_PREFIX: str = "service-account-"


class FeedbackWindow(BaseModel):
    """The time one caller spent on one task the scorer marked wrong."""

    task_id: str
    caller: str
    start: datetime
    end: datetime


def caller_name(
    client_id: str,
) -> str:
    """The username the brain records for an eval caller's client id."""
    return f"{SERVICE_ACCOUNT_PREFIX}{client_id}"


def failed_windows(
    tasks: list[dict[str, Any]],
    callers: list[str],
    metric: str = DEFAULT_METRIC,
    margin_seconds: float = DEFAULT_MARGIN_SECONDS,
) -> list[FeedbackWindow]:
    """The windows of every task that scored below 1 on ``metric``.

    Args:
        tasks: Task results from a round's report, with ``caller``,
            ``started_at`` and ``finished_at``.
        callers: Usernames by caller index.
        metric: The score that decides whether a task went right.
        margin_seconds: Widens each window, for clock skew between the runner
            and the registry. Each caller's tasks are far further apart.

    Raises:
        ValueError: A task lacks its caller or times; the run predates them.
    """
    margin = timedelta(seconds=margin_seconds)
    windows = []
    for task in tasks:
        if float(task[metric]) >= 1.0:
            continue
        if task.get("caller") is None or not task.get("started_at") or not task.get("finished_at"):
            raise ValueError(
                f"Task {task['task_id']} has no caller or times; rerun with this runner"
            )
        windows.append(
            FeedbackWindow(
                task_id=task["task_id"],
                caller=callers[task["caller"]],
                start=datetime.fromisoformat(task["started_at"]) - margin,
                end=datetime.fromisoformat(task["finished_at"]) + margin,
            )
        )
    return windows


def mongo_uri() -> str:
    """The registry database's URI from the environment. Never log it.

    Raises:
        ValueError: Neither form of credentials is set.
    """
    uri = os.environ.get("MONGODB_CONNECTION_STRING")
    if uri:
        return uri
    user = os.environ.get("DOCUMENTDB_USERNAME")
    password = os.environ.get("DOCUMENTDB_PASSWORD")
    if not user or not password:
        raise ValueError(
            "Oracle feedback needs MONGODB_CONNECTION_STRING, or DOCUMENTDB_USERNAME and "
            "DOCUMENTDB_PASSWORD, for the registry's database"
        )
    port = os.environ.get("DOCUMENTDB_PORT") or DEFAULT_PORT
    return (
        f"mongodb://{quote_plus(user)}:{quote_plus(password)}@localhost:{port}/"
        "?directConnection=true&authSource=admin"
    )


def searches_collection_name() -> str:
    """The brain's searches collection, with the registry's namespace."""
    namespace = os.environ.get("DOCUMENTDB_NAMESPACE") or DEFAULT_NAMESPACE
    return f"{SEARCHES_COLLECTION}_{namespace}"


def mark_failed(
    collection: Any,
    windows: list[FeedbackWindow],
) -> int:
    """Set every learned, succeeded search inside a window to failed.

    Args:
        collection: The brain's searches collection (pymongo).
        windows: From ``failed_windows``.

    Returns:
        How many search records changed.
    """
    marked = 0
    for window in windows:
        query = {
            "caller": window.caller,
            "created_at": {"$gte": window.start, "$lte": window.end},
            "outcome": OUTCOME_SUCCEEDED,
        }
        result = collection.update_many(query, {"$set": {"outcome": OUTCOME_FAILED}})
        marked += int(result.modified_count)
    logger.info(f"Oracle feedback: {marked} searches marked failed over {len(windows)} tasks")
    return marked

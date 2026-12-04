"""Constants for the brain that are not deployment settings."""

SEARCHES_COLLECTION: str = "brain_searches"
AUDIT_COLLECTION: str = "audit_events"
MCP_ACCESS_LOG_TYPE: str = "mcp_server_access"
TOOLS_CALL_METHOD: str = "tools/call"
SUCCESS_STATUS: str = "success"
# Usernames that name nobody; the brain learns nothing from these callers.
NO_USER_NAMES: frozenset[str] = frozenset({"", "anonymous", "unknown", "none", "null"})

OUTCOME_SUCCEEDED: str = "succeeded"
OUTCOME_FAILED: str = "failed"
OUTCOME_UNUSED: str = "unused"

SCOPE_YOU: str = "you"
SEARCH_ID_PREFIX: str = "srch_"
SEARCH_ID_BYTES: int = 16

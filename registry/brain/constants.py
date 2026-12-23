"""Constants for the brain that are not deployment settings."""

SEARCHES_COLLECTION: str = "brain_searches"
USE_CASES_COLLECTION: str = "brain_use_cases"
SKILL_LINKS_COLLECTION: str = "brain_skill_links"
SKILL_READS_COLLECTION: str = "brain_skill_reads"
LOCKS_COLLECTION: str = "brain_locks"
# The lease one registry process holds while it runs learning and share passes,
# or removes a caller from the shared use cases.
PASS_LOCK: str = "brain-passes"
# Seconds between tries for the pass lock while a caller waits to delete their history.
LOCK_RETRY_SECONDS: float = 0.5
# Seconds a share pass waits between batches, with the pass lock free, so a waiting
# history deletion (which tries every LOCK_RETRY_SECONDS) can take it.
SHARE_BATCH_PAUSE_SECONDS: float = 1.0
AUDIT_COLLECTION: str = "audit_events"
MCP_ACCESS_LOG_TYPE: str = "mcp_server_access"
TOOLS_CALL_METHOD: str = "tools/call"
SUCCESS_STATUS: str = "success"
API_ACCESS_LOG_TYPE: str = "registry_api_access"
# A SKILL.md read through GET /api/skills/{name}/content; group 1 is the skill name.
SKILL_CONTENT_PATH: str = r"^/api/skills/([^/]+)/content$"
# Tool search results read per skill step, and steps a worked_before entry's tools
# must share with a skill before the entry names it.
SKILL_SEARCH_RESULTS: int = 5
SKILL_MIN_COVER: int = 2
# A past search counts for a new use case when it scores at least this share of the
# closest successful one, so weak matches do not crowd out a close one (eval finding 74).
USE_CASE_SHARE_OF_BEST: float = 0.7
# Usernames that name nobody; the brain learns nothing from these callers.
NO_USER_NAMES: frozenset[str] = frozenset({"", "anonymous", "unknown", "none", "null"})

OUTCOME_SUCCEEDED: str = "succeeded"
OUTCOME_FAILED: str = "failed"
OUTCOME_UNUSED: str = "unused"

SCOPE_YOU: str = "you"
SCOPE_SHARED: str = "shared"
USE_CASE_ID_PREFIX: str = "uc_"
USE_CASE_ID_BYTES: int = 8
# Callers are kept in shared use cases only as this many hex characters of a SHA-256.
CALLER_HASH_CHARS: int = 16
SEARCH_ID_PREFIX: str = "srch_"
SEARCH_ID_BYTES: int = 16

# Use case terms: hex characters of each word's SHA-256 kept, and words left out.
TERM_HASH_CHARS: int = 16
TERM_STOPWORDS: frozenset[str] = frozenset(
    "a an and are as at be by for from has have i in is it its of on or our please "
    "the their them they this to was we what with you your".split()
)

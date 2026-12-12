"""Exit 1 unless search ranks the two re-enabled servers' tools first by name."""
import sys
from pathlib import Path
REPO = Path.cwd()  # run from the worktree root, as the batches do
sys.path.insert(0, str(REPO / "scripts")); sys.path.insert(0, str(REPO))
from api.registry_client import RegistryClient
from brain_eval.auth import TokenSource, load_client_credentials
from brain_eval.harness import ENTITY_TYPES, result_ids
token = TokenSource(load_client_credentials(REPO / ".oauth-tokens" / "admin-bot.json")).token(300)
c = RegistryClient(registry_url="http://localhost", token=token)
ok = True
for name, want in (("resolve-library-id", "context7/resolve-library-id"), ("microsoft_docs_search", "microsoft-learn/microsoft_docs_search")):
    top = result_ids(c.semantic_search(name, entity_types=ENTITY_TYPES["tool"], max_results=10), "tool")[:1]
    print("search check", name, "->", top)
    ok = ok and top == [want]
sys.exit(0 if ok else 1)

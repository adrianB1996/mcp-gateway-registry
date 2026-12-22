#!/usr/bin/env python3
"""Load the AppWorld corpus into the test registry.

Start ``scripts/brain_eval/fake_servers.py`` with the same corpus first. The registry's
security scan reads those stand-ins; the test's tool calls never go to them.

Usage:
    uv run python scripts/graph/appworld_load.py --corpus PATH.json
"""

import argparse
import logging
import sys
import time
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from brain_eval.corpus import Corpus  # noqa: E402
from brain_eval.harness import (  # noqa: E402
    disabled_servers,
    load_servers,
)
from brain_eval.run_retrieval import _client  # noqa: E402

from api.registry_client import InternalServiceRegistration  # noqa: E402

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

REGISTRY_URL: str = "http://localhost"
STAND_IN_URL: str = "http://host.docker.internal:9100"
CREDENTIALS: Path = _REPO_ROOT.parent / "brain-eval" / ".oauth-tokens" / "admin-bot.json"


def registry_client() -> object:
    """A client for the local test registry that renews its own token."""
    return _client(
        argparse.Namespace(
            registry_url=REGISTRY_URL, client_credentials=CREDENTIALS, token_file=None
        )
    )


def main() -> None:
    """Register every server and say which ones the security scan switched off."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--corpus", type=Path, required=True)
    args = parser.parse_args()
    client = registry_client()
    corpus = Corpus.model_validate_json(args.corpus.read_text(encoding="utf-8"))
    start = time.time()
    count = load_servers(client, corpus.servers, STAND_IN_URL, InternalServiceRegistration)
    off = disabled_servers(client, corpus.servers)
    logger.info(f"Loaded {count} servers in {(time.time() - start) / 60:.1f} minutes")
    logger.info(f"Switched off by the security scan: {len(off)} {off}")


if __name__ == "__main__":
    main()

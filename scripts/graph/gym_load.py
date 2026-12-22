#!/usr/bin/env python3
"""Load the EnterpriseOps-Gym corpus and its skills into the test registry.

Plan: ``eval_docs/kg-ontology-search/context-graph-plan.md``.

Start ``scripts/brain_eval/fake_servers.py`` with the same corpus first.

Usage:
    uv run python scripts/graph/gym_load.py --skill-base-url URL [--skills-only]
"""

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from types import SimpleNamespace

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from brain_eval.corpus import Corpus  # noqa: E402
from brain_eval.harness import (  # noqa: E402
    disabled_servers,
    load_servers,
    load_skills,
)
from brain_eval.run_retrieval import _client  # noqa: E402

from api.registry_client import (  # noqa: E402
    InternalServiceRegistration,
    SkillRegistrationRequest,
)
from graph.gym_build import GYM_DIR  # noqa: E402

logger = logging.getLogger(__name__)

REGISTRY_URL: str = "http://localhost"
# The stand-in servers of scripts/brain_eval/fake_servers.py, which the registry's security
# scan reads. They must be running. Tool calls in this test never go to them.
STAND_IN_URL: str = "http://host.docker.internal:9100"
DEFAULT_CREDENTIALS: Path = _REPO_ROOT.parent / "brain-eval" / ".oauth-tokens" / "admin-bot.json"


def registry_client(credentials: Path = DEFAULT_CREDENTIALS) -> object:
    """Return a client for the local test registry that renews its own token."""
    return _client(
        argparse.Namespace(
            registry_url=REGISTRY_URL, client_credentials=credentials, token_file=None
        )
    )


def main() -> None:
    """Register the servers, then the skills."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skill-base-url", required=True)
    parser.add_argument("--skills-only", action="store_true")
    args = parser.parse_args()
    client = registry_client()
    start = time.time()
    if not args.skills_only:
        corpus = Corpus.model_validate_json((GYM_DIR / "corpus.json").read_text(encoding="utf-8"))
        count = load_servers(client, corpus.servers, STAND_IN_URL, InternalServiceRegistration)
        # Search hides a server that failed its security scan, so say which ones did.
        off = disabled_servers(client, corpus.servers)
        logger.info(f"Loaded {count} servers; switched off by the security scan: {len(off)} {off}")
    skills = [
        SimpleNamespace(**skill)
        for skill in json.loads((GYM_DIR / "skills.json").read_text(encoding="utf-8"))
    ]
    count = load_skills(client, skills, args.skill_base_url, SkillRegistrationRequest, None)
    logger.info(f"Loaded {count} skills; {(time.time() - start) / 60:.1f} minutes in all")


if __name__ == "__main__":
    main()

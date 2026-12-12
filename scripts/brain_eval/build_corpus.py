#!/usr/bin/env python3
"""Build the frozen brain-eval corpus from the hand-written domain files.

Reads ``tests/fixtures/brain_eval/domains/*.yaml``, adds the generated tools,
tasks, lookups and collision cases, and writes ``corpus.json`` next to the
domain directory, plus one ``skills/<name>/SKILL.md`` per skill. With ``--scale``, it also writes padded corpora (for example
1,000 and 10,000 tools) and records each file's SHA-256 in ``manifest.json``, so
anyone can check that their padded corpus matches the one the baseline used.

It also writes ``corpus-flows.json`` from ``tests/fixtures/brain_eval/flows/*.yaml``:
every core server and skill plus the flow files' own servers, with only the
long cross-server goals as tasks (finding 52). Its hash is in the manifest too.

And ``corpus-enterprise.json`` from ``tests/fixtures/brain_eval/enterprise/*.yaml``,
the same way: every core server and skill plus the enterprise pack's servers and
skills, with only its goals as tasks, for the shared use case test.

Usage:
    # Rebuild corpus.json and the manifest after editing a domain file
    uv run python scripts/brain_eval/build_corpus.py

    # Also write padded corpora to a scratch directory
    uv run python scripts/brain_eval/build_corpus.py --scale 1000 --scale 10000 \\
        --padded-dir /tmp/brain-eval

    # Pad the enterprise corpus to 5,000 tools, half of them look-alike copies of its
    # servers (another region, business unit or stage of life, same tool names)
    uv run python scripts/brain_eval/build_corpus.py --lookalike 5000 \\
        --padded-dir /tmp/brain-eval

    # Check that the committed corpus.json is up to date (exits 1 if not)
    uv run python scripts/brain_eval/build_corpus.py --check
"""

import argparse
import hashlib
import json
import logging
import sys
import time
from pathlib import Path

import yaml

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from brain_eval.corpus import (  # noqa: E402
    DEFAULT_SEED,
    LOOKALIKE_DEFAULT_SHARE,
    Corpus,
    CorpusError,
    DomainFile,
    build_core,
    build_flows,
    pad_corpus,
    pad_lookalike,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

FIXTURE_DIR: Path = _REPO_ROOT / "tests" / "fixtures" / "brain_eval"
DOMAINS_DIR: Path = FIXTURE_DIR / "domains"
CORPUS_FILE: Path = FIXTURE_DIR / "corpus.json"
FLOWS_DIR: Path = FIXTURE_DIR / "flows"
FLOWS_FILE: Path = FIXTURE_DIR / "corpus-flows.json"
ENTERPRISE_DIR: Path = FIXTURE_DIR / "enterprise"
ENTERPRISE_FILE: Path = FIXTURE_DIR / "corpus-enterprise.json"
MANIFEST_FILE: Path = FIXTURE_DIR / "manifest.json"
SKILLS_DIR: Path = FIXTURE_DIR / "skills"
DEFAULT_SCALES: tuple[int, ...] = (1000, 10000)


def load_domains(
    directory: Path,
) -> list[DomainFile]:
    """Parse every domain file in a directory, in file-name order.

    Raises:
        CorpusError: The directory has no domain files, or one fails to parse.
    """
    paths = sorted(directory.glob("*.yaml"))
    if not paths:
        raise CorpusError(f"No domain files (*.yaml) in {directory}")
    domains: list[DomainFile] = []
    for path in paths:
        try:
            domains.append(
                DomainFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
            )
        except (yaml.YAMLError, ValueError) as error:
            raise CorpusError(f"{path.name}: {error}") from error
    return domains


def corpus_json(
    corpus: Corpus,
) -> str:
    """Serialize a corpus the same way every time, so its hash is stable."""
    return json.dumps(corpus.model_dump(mode="json"), indent=1, sort_keys=True) + "\n"


def skill_files(
    corpus: Corpus,
) -> dict[Path, str]:
    """Return each skill's SKILL.md, keyed by its path under ``skills/``.

    The registry fetches a skill's SKILL.md by URL when it is registered, and its
    SSRF guard refuses local addresses, so the harness registers these files by
    their URL in this repository.
    """
    return {
        SKILLS_DIR / skill.name / "SKILL.md": (
            f"---\nname: {skill.name}\ndescription: {skill.description}\n---\n\n{skill.body.rstrip()}\n"
        )
        for skill in corpus.skills
    }


def _sha256(
    text: str,
) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def build_manifest(
    core: Corpus,
    scales: tuple[int, ...],
    padded_dir: Path | None,
    flows: Corpus | None = None,
    enterprise: Corpus | None = None,
) -> dict:
    """Pad the corpus to each scale, optionally write it, and return the manifest.

    With ``flows`` or ``enterprise``, the manifest also records that corpus's hash.
    """
    manifest: dict = {
        "seed": core.seed,
        "core": {"sha256": _sha256(corpus_json(core)), **core.stats()},
        "scales": {},
    }
    if flows is not None:
        manifest["flows"] = {"sha256": _sha256(corpus_json(flows)), **flows.stats()}
    if enterprise is not None:
        manifest["enterprise"] = {
            "sha256": _sha256(corpus_json(enterprise)),
            **enterprise.stats(),
        }
    for scale in scales:
        padded = pad_corpus(core, scale)
        text = corpus_json(padded)
        manifest["scales"][str(scale)] = {
            "sha256": _sha256(text),
            "tools": padded.tool_count(),
            "servers": len(padded.servers),
        }
        if padded_dir is not None:
            padded_dir.mkdir(parents=True, exist_ok=True)
            path = padded_dir / f"corpus_{scale}.json"
            # LF on every platform, so the file matches the hash in manifest.json.
            path.write_text(text, encoding="utf-8", newline="\n")
            logger.info(f"Wrote {path} ({padded.tool_count()} tools)")
    return manifest


def write_lookalike(
    enterprise: Corpus,
    targets: list[int],
    share: float,
    padded_dir: Path,
) -> None:
    """Write the enterprise corpus padded with look-alikes and filler to each target."""
    padded_dir.mkdir(parents=True, exist_ok=True)
    for target in targets:
        padded = pad_lookalike(enterprise, target, share)
        text = corpus_json(padded)
        path = padded_dir / f"corpus-enterprise-lookalike-{target}.json"
        path.write_text(text, encoding="utf-8", newline="\n")
        lookalikes = [s for s in padded.servers if s.padding and not s.name.startswith("pad-")]
        logger.info(
            f"Wrote {path}: {padded.tool_count()} tools on {len(padded.servers)} servers, "
            f"{sum(len(s.tools) for s in lookalikes)} tools on {len(lookalikes)} look-alike "
            f"servers, sha256 {_sha256(text)}"
        )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Build the frozen brain-eval corpus from the domain files.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""Examples:
  uv run python scripts/brain_eval/build_corpus.py
  uv run python scripts/brain_eval/build_corpus.py --scale 1000 --padded-dir /tmp/brain-eval
  uv run python scripts/brain_eval/build_corpus.py --check
""",
    )
    parser.add_argument(
        "--domains", type=Path, default=DOMAINS_DIR, help=f"Domain files (default: {DOMAINS_DIR})"
    )
    parser.add_argument(
        "--flows", type=Path, default=FLOWS_DIR, help=f"Long-flow goal files (default: {FLOWS_DIR})"
    )
    parser.add_argument(
        "--seed", type=int, default=DEFAULT_SEED, help=f"Padding seed (default: {DEFAULT_SEED})"
    )
    parser.add_argument(
        "--scale",
        type=int,
        action="append",
        default=None,
        help="Tool count to pad to; repeatable (default: 1000 and 10000)",
    )
    parser.add_argument("--padded-dir", type=Path, default=None, help="Write padded corpora here")
    parser.add_argument(
        "--lookalike",
        type=int,
        action="append",
        default=None,
        help="Also pad the enterprise corpus to this many tools with look-alike copies of its "
        "servers and filler; repeatable; needs --padded-dir",
    )
    parser.add_argument(
        "--lookalike-share",
        type=float,
        default=LOOKALIKE_DEFAULT_SHARE,
        help=f"Share of the added tools from look-alikes (default: {LOOKALIKE_DEFAULT_SHARE})",
    )
    parser.add_argument(
        "--check", action="store_true", help="Fail if corpus.json or manifest.json is out of date"
    )
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    return parser.parse_args()


def main() -> int:
    """Build or check the corpus and return the process exit code."""
    args = _parse_args()
    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)
    scales = tuple(args.scale) if args.scale else DEFAULT_SCALES
    started = time.perf_counter()
    try:
        domains = load_domains(args.domains)
        core = build_core(domains, seed=args.seed)
        flows = build_flows(domains, load_domains(args.flows), seed=args.seed)
        enterprise = build_flows(domains, load_domains(ENTERPRISE_DIR), seed=args.seed)
    except CorpusError as error:
        logger.error(str(error))
        return 1
    logger.info(f"Core corpus:\n{json.dumps(core.stats(), indent=2)}")
    logger.info(f"Flow corpus:\n{json.dumps(flows.stats(), indent=2)}")
    manifest = build_manifest(core, scales, args.padded_dir, flows=flows, enterprise=enterprise)
    if args.lookalike:
        if args.padded_dir is None:
            logger.error("--lookalike needs --padded-dir")
            return 1
        try:
            write_lookalike(enterprise, args.lookalike, args.lookalike_share, args.padded_dir)
        except CorpusError as error:
            logger.error(str(error))
            return 1
    outputs = {
        CORPUS_FILE: corpus_json(core),
        FLOWS_FILE: corpus_json(flows),
        ENTERPRISE_FILE: corpus_json(enterprise),
        MANIFEST_FILE: json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        **skill_files(core),
    }
    if args.check:
        stale = [
            str(path.relative_to(FIXTURE_DIR))
            for path, fresh in outputs.items()
            if not path.exists() or path.read_text(encoding="utf-8") != fresh
        ]
        if stale:
            logger.error(
                f"Out of date: {', '.join(stale)}. Run scripts/brain_eval/build_corpus.py and commit the result."
            )
            return 1
        logger.info(
            "corpus.json, corpus-flows.json, corpus-enterprise.json, manifest.json and the "
            "SKILL.md files are up to date"
        )
        return 0

    for path, content in outputs.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8", newline="\n")
    logger.info(
        f"Wrote {len(outputs)} files under {FIXTURE_DIR} in {time.perf_counter() - started:.1f}s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Find MCP-Atlas tool descriptions in the source of each pinned server package.

MCP-Atlas names its 220 tools but does not describe them. Its server template
pins the package behind each of the 36 servers. This script downloads each
pinned package as an archive (npm tarball, PyPI file or GitHub archive at the
pinned commit), unpacks it as data into its own directory, never runs it, and
looks for each tool's description next to the tool's name in the source text.
Tools it cannot find are listed, not guessed.

Usage:
    uv run python scripts/graph/atlas_tool_sources.py \\
        --template .scratchpad/graph/data/mcp-atlas-repo/mcp_server_template.json \\
        --atlas .scratchpad/graph/data/mcp-atlas/MCP-Atlas.parquet \\
        --source-dir .scratchpad/graph/data/atlas-src \\
        --output .scratchpad/graph/atlas-tools.json
"""

import argparse
import io
import json
import logging
import re
import sys
import tarfile
import zipfile
from pathlib import Path

import httpx
import polars as pl

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

HTTP_TIMEOUT_SECONDS: float = 60.0
MAX_ARCHIVE_BYTES: int = 100_000_000
SOURCE_SUFFIXES: tuple[str, ...] = (".js", ".mjs", ".cjs", ".ts", ".py")
SKIP_PARTS: frozenset[str] = frozenset({"node_modules", "test", "tests", "__tests__", "examples"})
NEAR_CHARS: int = 2500
_NPM_SPEC = re.compile(r"^(@?[^@\s]+)@([\w.\-]+)$")
_PYPI_SPEC = re.compile(r"^([\w.\-]+)==([\w.\-]+)$")
_GITHUB_HASH = re.compile(r"github\.com/([\w.\-]+)/([\w.\-]+?)(?:\.git)?[#@]([0-9a-f]{7,40})")
_DESCRIPTION = re.compile(
    r"""description["']?\s*[:=]\s*(?:\(\s*)?(["'`])((?:\\.|(?!\1).){8,1500}?)\1""", re.S
)
# server.tool("name", "description", ...) in the TypeScript SDK.
_POSITIONAL = re.compile(r"""^\s*,\s*(["'`])((?:\\.|(?!\1).){8,1500}?)\1""", re.S)
_DOCSTRING = re.compile(r'"""(.*?)"""', re.S)


def _archive_url(
    client: httpx.Client,
    args: list[str],
) -> tuple[str, str]:
    """Return (url, kind) for the pinned package in a template entry's args."""
    for arg in args:
        match = _GITHUB_HASH.search(arg)
        if match:
            owner, repo, commit = match.groups()
            return f"https://codeload.github.com/{owner}/{repo}/tar.gz/{commit}", "tar"
    for arg in args:
        match = _PYPI_SPEC.match(arg)
        if match:
            name, version = match.groups()
            meta = client.get(f"https://pypi.org/pypi/{name}/{version}/json").json()
            files = sorted(meta["urls"], key=lambda f: f["packagetype"] != "sdist")
            url = files[0]["url"]
            return url, "zip" if url.endswith((".whl", ".zip")) else "tar"
    for arg in args:
        match = _NPM_SPEC.match(arg)
        if match and not arg.startswith("-"):
            name, version = match.groups()
            meta = client.get(f"https://registry.npmjs.org/{name}/{version}").json()
            return meta["dist"]["tarball"], "tar"
    raise ValueError(f"no pinned package in {args}")


def _unpack(
    data: bytes,
    kind: str,
    target: Path,
) -> None:
    """Unpack an archive as data only: no links, no paths outside ``target``."""
    target.mkdir(parents=True, exist_ok=True)
    if kind == "tar":
        with tarfile.open(fileobj=io.BytesIO(data), mode="r:*") as archive:
            archive.extractall(target, filter="data")
        return
    root = target.resolve()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for member in archive.infolist():
            path = (target / member.filename).resolve()
            if not path.is_relative_to(root):
                raise ValueError(f"unsafe path in archive: {member.filename}")
        archive.extractall(target)


def fetch_sources(
    template: dict,
    source_dir: Path,
) -> dict[str, str]:
    """Download and unpack each server's pinned package; return server -> URL."""
    fetched = {}
    with httpx.Client(timeout=HTTP_TIMEOUT_SECONDS, follow_redirects=True) as client:
        for server, entry in sorted(template.items()):
            target = source_dir / server
            if target.exists():
                fetched[server] = "cached"
                continue
            try:
                url, kind = _archive_url(client, [str(a) for a in entry.get("args", [])])
                response = client.get(url)
                response.raise_for_status()
                if len(response.content) > MAX_ARCHIVE_BYTES:
                    raise ValueError(f"archive too large: {len(response.content)} bytes")
                _unpack(response.content, kind, target)
                fetched[server] = url
                logger.info(f"{server}: {len(response.content) // 1024} KB from {url}")
            except (httpx.HTTPError, ValueError, KeyError, tarfile.TarError) as e:
                logger.error(f"{server}: {e}")
    return fetched


def _source_files(
    root: Path,
) -> list[Path]:
    files = []
    for path in root.rglob("*"):
        if path.suffix in SOURCE_SUFFIXES and path.is_file():
            if not SKIP_PARTS & set(part.lower() for part in path.parts):
                files.append(path)
    return sorted(files, key=lambda p: (p.suffix == ".ts", ".map" in p.name, str(p)))


def find_description(
    tool: str,
    files: list[Path],
) -> tuple[str, str] | None:
    """Return (description, file) for the first place the tool name is defined."""
    quoted = re.compile(rf"""["'`]{re.escape(tool)}["'`]""")
    python_def = re.compile(rf"def {re.escape(tool)}\s*\(")
    for path in files:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for match in quoted.finditer(text):
            found = _POSITIONAL.match(text[match.end() : match.end() + NEAR_CHARS])
            if found:
                return found.group(2).replace("\\n", " ").strip(), str(path)
            found = _DESCRIPTION.search(text, match.end(), match.end() + NEAR_CHARS)
            if found:
                return found.group(2).replace("\\n", " ").strip(), str(path)
        match = python_def.search(text)
        if match:
            doc = _DOCSTRING.search(text, match.end(), match.end() + NEAR_CHARS)
            if doc:
                return " ".join(doc.group(1).split()), str(path)
    return None


def atlas_tools(
    atlas_path: Path,
) -> dict[str, dict]:
    """Return every enabled MCP-Atlas tool with any parameter lists it has."""
    tools: dict[str, dict] = {}
    for value in pl.read_parquet(atlas_path)["ENABLED_TOOLS"]:
        for entry in json.loads(value):
            name = entry if isinstance(entry, str) else entry["name"]
            params = {} if isinstance(entry, str) else entry
            known = tools.setdefault(name, {})
            for field in ("requiredParams", "optionalParams"):
                if field in params:
                    known[field] = params[field]
    return tools


def _split_name(
    full_name: str,
    servers: list[str],
) -> tuple[str, str]:
    """'github_search_code' -> ('github', 'search_code'), longest server first; unknown servers split at the first underscore."""
    for server in sorted(servers, key=len, reverse=True):
        if full_name.startswith(server + "_"):
            return server, full_name[len(server) + 1 :]
    server, _, tool = full_name.partition("_")
    logger.warning(f"{full_name}: server {server!r} is not in the template")
    return server, tool


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Find MCP-Atlas tool descriptions in pinned package sources",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--template", type=Path, required=True)
    parser.add_argument("--atlas", type=Path, required=True)
    parser.add_argument("--source-dir", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    return parser.parse_args()


def main() -> int:
    """Fetch sources, find descriptions, and write what was and was not found."""
    args = _parse_args()
    template = json.loads(args.template.read_text(encoding="utf-8"))
    template = template.get("mcpServers", template)
    fetched = fetch_sources(template, args.source_dir)
    files_by_server = {s: _source_files(args.source_dir / s) for s in fetched}
    found, missing = [], []
    for full_name, params in sorted(atlas_tools(args.atlas).items()):
        server, tool = _split_name(full_name, list(template))
        hit = find_description(tool, files_by_server.get(server, []))
        row = {"server": server, "name": tool, "atlas_name": full_name, **params}
        if hit:
            row["description"], row["source_file"] = hit[0], hit[1]
            found.append(row)
        else:
            missing.append(row)
    report = {"tools": len(found) + len(missing), "found": len(found), "missing": len(missing)}
    args.output.write_text(
        json.dumps({"sources": fetched, "found": found, "missing": missing}, indent=1) + "\n",
        encoding="utf-8",
    )
    logger.info(f"Descriptions:\n{json.dumps(report, indent=2)}")
    logger.info(f"Missing: {[row['atlas_name'] for row in missing]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

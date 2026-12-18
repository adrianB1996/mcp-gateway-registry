#!/usr/bin/env python3
"""Graph search behind the gateway, for agent runs (plan, next steps, step 3).

A copy of the gateway's own MCP server (``servers/mcpgw``, same image, same
tools, names, descriptions and instructions) is started with its registry
address pointed here. This service answers ``POST /api/search/semantic`` with
graph search, in the registry's response shape, and passes every other request
through to the registry unchanged. So the agent sees exactly the surface it
sees with the registry's own search, and every tool call it makes still goes
through the gateway and into the audit log that feedback learns from.

Ranking for one search (every weight fixed before any run):

1. Graph search's tool score (``graph_search.py``): tool text and server
   context, no per-tool actions; ``--mode full`` adds the server's extracted
   system, capabilities and domain and the main-instance rule.
2. Skills: each registered skill's similarity to the query (at least 0) is
   added to the tools its ``allowed_tools`` lists (finding 12).
3. With ``--feedback``: the caller's SOLVED_BY boost (scaled to 1, weight 1),
   and Personalized PageRank over the caller's NEXT links from the top 10
   tools (scaled to 1, weight 0.5), as in the MCP-Atlas graph search.

Eval-only: the caller is read from the forwarded bearer token without checking
its signature, which the gateway has already checked. Bind to 127.0.0.1 only.

Usage:
    uv run python scripts/graph/graph_service.py \\
        --snapshot .scratchpad/graph/snapshot-lookalike-5000.json \\
        --extraction .scratchpad/graph/extraction-lookalike-5000-gemma4-12b-v4.json \\
        --mode full --feedback --state-dir .scratchpad/graph/service/full-feedback
"""

import argparse
import base64
import json
import logging
import math
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import httpx
import numpy as np
import uvicorn
from fastapi import FastAPI, Request, Response

sys.path[:0] = [str(Path(__file__).resolve().parents[1]), str(Path(__file__).resolve().parents[2])]

from brain_eval.auth import (  # noqa: E402
    TokenSource,
    load_client_credentials,
)

from graph import graph_search  # noqa: E402
from graph.atlas_search import personalized_pagerank  # noqa: E402
from graph.graph_feedback import (  # noqa: E402
    FeedbackStore,
    learn_window,
    tool_id,
)
from graph.graph_search import GraphSearch  # noqa: E402
from graph.load_graph import _merge_synonyms  # noqa: E402
from graph.run_gate import (  # noqa: E402
    DEFAULT_MINILM_PATH,
    _minilm_embedder,
)
from graph.snapshot import load_snapshot  # noqa: E402
from registry.brain.constants import (  # noqa: E402
    AUDIT_COLLECTION,
    MCP_ACCESS_LOG_TYPE,
    SUCCESS_STATUS,
    TOOLS_CALL_METHOD,
)
from registry.brain.learning import Call  # noqa: E402
from registry.brain.memory import use_case_terms  # noqa: E402
from registry.brain.schemas import ToolRef  # noqa: E402
from registry.repositories.documentdb.search_repository import (  # noqa: E402
    _score_tool_relevance,
    _tokenize_query,
)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_HOST: str = "127.0.0.1"
DEFAULT_PORT: int = 9200
DEFAULT_REGISTRY_URL: str = "http://localhost"
DEFAULT_MONGO_URL: str = "mongodb://localhost:27017/?directConnection=true"
# The registry's per-type share of a search's results (search_repository.py).
SOFT_CAP_RATIO: float = 0.6
DEFAULT_GATEWAY_PATHS: str = (
    "/airegistry-tools,/airegistry-tools-graph,/airegistry-tools-graph-full"
)
WEIGHT_SKILL: float = 1.0
WEIGHT_LEARNED: float = 1.0
WEIGHT_NEXT: float = 0.5
SEEDS: int = 10
MATCHING_TOOLS_PER_SERVER: int = 3
MAX_RESULTS_CAP: int = 50
MAX_USE_CASE_CHARS: int = 512
REGISTRY_TIMEOUT_SECONDS: float = 60.0
TOKEN_MIN_SECONDS: int = 60
HOP_HEADERS: frozenset[str] = frozenset(
    {"host", "content-length", "transfer-encoding", "connection", "content-encoding"}
)


def _caller(
    headers: Any,
) -> str:
    """The caller's username from the forwarded bearer token (signature not checked)."""
    for name in ("x-authorization", "authorization"):
        value = headers.get(name, "")
        if value.lower().startswith("bearer ") and value.count(".") == 2:
            payload = value.split()[1].split(".")[1]
            claims = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
            return str(claims.get("preferred_username") or claims.get("sub") or "unknown")
    return "unknown"


def _distribute(
    candidates: list[tuple[str, int, float]],
    limit: int,
) -> list[tuple[str, int, float]]:
    """Pick ``limit`` (type, index, score) entries the way the registry does.

    Mirrors ``_distribute_results`` in the registry's search repository: by
    score, no type takes more than 60% of the slots while another type still
    has entries below, and skipped entries backfill any slots left.
    """
    ranked = sorted(candidates, key=lambda c: -c[2])
    cap = max(1, math.ceil(limit * SOFT_CAP_RATIO))
    counts: dict[str, int] = {}
    selected, skipped = [], []
    for position, entry in enumerate(ranked):
        if len(selected) >= limit:
            break
        kind = entry[0]
        others_below = any(c[0] != kind for c in ranked[position + 1 :])
        if counts.get(kind, 0) >= cap and others_below:
            skipped.append(entry)
            continue
        selected.append(entry)
        counts[kind] = counts.get(kind, 0) + 1
    for entry in skipped:
        if len(selected) >= limit:
            break
        selected.append(entry)
    return selected


def _tool_list_limit(
    limit: int,
) -> int:
    """The registry's top-level tools count: ``_tool_extraction_limit``."""
    return max(3, math.ceil(limit * SOFT_CAP_RATIO))


def _env_values(
    env_file: Path,
    prefix: str,
) -> dict[str, str]:
    values = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        if line.startswith(prefix) and "=" in line:
            key, value = line.split("=", 1)
            values[key] = value.strip().strip('"').strip("'")
    return values


def _registry_get(
    client: httpx.Client,
    tokens: TokenSource,
    url: str,
    params: dict[str, Any] | None = None,
) -> Any:
    headers = {"Authorization": f"Bearer {tokens.token(TOKEN_MIN_SECONDS)}"}
    response = client.get(url, headers=headers, params=params)
    response.raise_for_status()
    return response.json()


def _load_registry_servers(
    args: argparse.Namespace,
    paths: list[str],
    tokens: TokenSource,
) -> dict[str, dict]:
    """Each snapshot server's details as the registry returns them, cached on disk."""
    cache = args.state_dir / "registry-servers.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    servers = {}
    with httpx.Client(timeout=REGISTRY_TIMEOUT_SECONDS) as client:
        for path in paths:
            servers[path] = _registry_get(client, tokens, f"{args.registry_url}/api/servers{path}")
    cache.write_text(json.dumps(servers), encoding="utf-8")
    logger.info(f"Fetched {len(servers)} servers from the registry")
    return servers


def _load_skills(
    args: argparse.Namespace,
    tokens: TokenSource,
) -> list[dict]:
    """The registry's enabled skills, with their allowed tools as tool ids."""
    with httpx.Client(timeout=REGISTRY_TIMEOUT_SECONDS) as client:
        data = _registry_get(
            client, tokens, f"{args.registry_url}/api/skills", {"limit": 500, "offset": 0}
        )
    skills = []
    for skill in data.get("skills", []):
        if not skill.get("is_enabled", True):
            continue
        tools = [
            tool_id(ref["server_path"], ref["tool_name"])
            for ref in skill.get("allowed_tools") or []
            if ref.get("server_path") and ref.get("tool_name")
        ]
        # The listing names a skill "name"; search results name it "skill_name".
        name = skill.get("skill_name") or skill.get("name")
        skills.append({**skill, "skill_name": name, "tool_ids": tools})
    logger.info(
        f"{len(skills)} enabled skills, {sum(bool(s['tool_ids']) for s in skills)} with tools"
    )
    return skills


def _extraction(
    args: argparse.Namespace,
    snapshot_sha: str,
) -> dict:
    extraction = json.loads(args.extraction.read_text(encoding="utf-8"))
    if extraction["snapshot_sha256"] != snapshot_sha:
        raise ValueError("The extraction was built from another snapshot")
    if args.mode != "full":
        return extraction
    merged = args.state_dir / f"merged-{snapshot_sha[:12]}.json"
    if merged.exists():
        return json.loads(merged.read_text(encoding="utf-8"))
    logger.info("Merging synonym labels (slow, once per extraction)")
    extraction, _ = _merge_synonyms(extraction)
    merged.write_text(json.dumps(extraction), encoding="utf-8")
    return extraction


class GraphService:
    """Graph search, skills and feedback for one run setup."""

    def __init__(
        self,
        args: argparse.Namespace,
    ) -> None:
        self._args = args
        args.state_dir.mkdir(parents=True, exist_ok=True)
        snapshot, snapshot_sha = load_snapshot(args.snapshot)
        graph_search.WEIGHT_ACTION = 0.0
        self.embed: Callable[[list[str]], dict[str, list[float]]] = _minilm_embedder(
            DEFAULT_MINILM_PATH, args.state_dir / "vectors.json"
        )
        full = args.mode == "full"
        self.search = GraphSearch(
            snapshot,
            _extraction(args, snapshot_sha),
            self.embed,
            use_concepts=full,
            scope_rule=full,
        )
        self._tool_of = {(t.server_id, t.name): t.tool_id for t in self.search.tools}
        self._tool_by_id = {t.tool_id: t for t in self.search.tools}
        tokens = TokenSource(load_client_credentials(args.admin_credentials))
        self.registry = _load_registry_servers(args, sorted(self.search.servers), tokens)
        self.skills = _load_skills(args, tokens)
        texts = [
            f"{s.get('name') or s.get('skill_name')}: {s.get('description', '')}"
            for s in self.skills
        ]
        vectors = self.embed(texts) if texts else {}
        self._skill_matrix = np.array([vectors[t] for t in texts]) if texts else np.zeros((0, 1))
        self.store = FeedbackStore(args.state_dir / "feedback.json") if args.feedback else None
        self._gateway_paths = {p.strip() for p in args.gateway_paths.split(",") if p.strip()}

    def _graph_id(self, route: str, tool: str) -> str:
        return self._tool_of.get((route, tool), tool_id(route, tool))

    def _scores(
        self,
        caller: str,
        query: str,
        vector: list[float],
        use_case_vector: list[float] | None,
        terms: list[str],
    ) -> tuple[dict[str, float], list[float]]:
        scores = self.search.score_tools(query)
        skill_scores = (self._skill_matrix @ np.array(vector)).tolist() if self.skills else []
        for skill, score in zip(self.skills, skill_scores, strict=True):
            for tool in skill["tool_ids"]:
                key = self._graph_id(*tool.rsplit("/", 1))
                if key in scores:
                    scores[key] += WEIGHT_SKILL * max(0.0, score)
        if self.store is None:
            return scores, skill_scores
        for tool, boost in self.store.solved_by(caller, vector, use_case_vector, terms).items():
            key = self._graph_id(*tool.rsplit("/", 1))
            if key in scores:
                scores[key] += WEIGHT_LEARNED * boost
        links = self.store.next_links(caller)
        if links:
            links = {
                self._graph_id(*a.rsplit("/", 1)): {
                    self._graph_id(*b.rsplit("/", 1)): w for b, w in out.items()
                }
                for a, out in links.items()
            }
            top = sorted(scores, key=lambda t: -scores[t])[:SEEDS]
            ppr = personalized_pagerank(links, {t: max(scores[t], 0.0) for t in top})
            peak = max(ppr.values(), default=0.0)
            for tool, mass in ppr.items():
                if peak > 0 and tool in scores:
                    scores[tool] += WEIGHT_NEXT * mass / peak
        return scores, skill_scores

    def _tool_entry(self, graph_tool_id: str, score: float) -> dict[str, Any]:
        tool = self._tool_by_id[graph_tool_id]
        server = self.registry.get(tool.server_id, {})
        listed = {t.get("name"): t for t in server.get("tool_list") or []}
        info = listed.get(tool.name, {})
        return {
            "server_path": tool.server_id,
            "server_name": server.get("server_name", ""),
            "tool_name": tool.name,
            "description": info.get("description", ""),
            "inputSchema": info.get("inputSchema") or info.get("input_schema"),
            "relevance_score": score,
            "similarity_score": score,
            "match_context": info.get("description", ""),
            "endpoint_url": server.get("endpoint_url") or server.get("mcp_endpoint"),
            "ui_resource_uri": None,
            "annotations": info.get("annotations"),
        }

    def _keyword_tools(self, path: str, query: str, have: list[dict]) -> list[dict]:
        """The server's tools the registry would attach: any query word in name or text.

        Uses the registry's own rule (``_score_tool_relevance``), so a graph
        answer carries as many of a server's tools as a registry answer does.
        """
        tokens = _tokenize_query(query)
        names = {t["tool_name"] for t in have}
        extra = []
        for listed in self.registry.get(path, {}).get("tool_list") or []:
            name = listed.get("name", "")
            score = _score_tool_relevance(name, listed.get("description") or "", tokens)
            if score > 0 and name not in names:
                graph_id = self._graph_id(path, name)
                if graph_id in self._tool_by_id:
                    extra.append(self._tool_entry(graph_id, score))
        return have + extra

    def _server_entry(self, path: str, score: float, tools: list[dict]) -> dict[str, Any]:
        server = self.registry.get(path, {})
        entry = {k: v for k, v in server.items() if k not in ("tool_list", "metadata")}
        entry.update(
            {
                "path": path,
                "relevance_score": score,
                "similarity_score": score,
                "match_context": server.get("description", ""),
                "matching_tools": [
                    {
                        k: t[k]
                        for k in (
                            "tool_name",
                            "description",
                            "relevance_score",
                            "inputSchema",
                            "annotations",
                        )
                    }
                    | {"match_context": t["description"], "ui_resource_uri": None}
                    for t in tools
                ],
                "metadata": None,
            }
        )
        return entry

    def answer(self, caller: str, body: dict[str, Any]) -> dict[str, Any]:
        """Answer one search in the registry's response shape."""
        query = str(body.get("query", ""))
        use_case = str(body.get("use_case") or "")[:MAX_USE_CASE_CHARS] or None
        limit = max(1, min(int(body.get("max_results") or 10), MAX_RESULTS_CAP))
        texts = [query] + ([use_case] if use_case else [])
        vectors = self.embed(texts)
        vector = vectors[query]
        use_case_vector = vectors[use_case] if use_case else None
        terms = use_case_terms(use_case) if use_case else []
        scores, skill_scores = self._scores(caller, query, vector, use_case_vector, terms)
        ranked = sorted(scores, key=lambda t: -scores[t])
        peak = max(scores[ranked[0]], 1e-9) if ranked else 1.0
        tools = [self._tool_entry(t, scores[t] / peak) for t in ranked[: _tool_list_limit(limit)]]
        by_server: dict[str, list[dict]] = {}
        for graph_tool_id in ranked:
            path = self._tool_by_id[graph_tool_id].server_id
            if len(by_server) >= limit and path not in by_server:
                continue
            group = by_server.setdefault(path, [])
            if len(group) < MATCHING_TOOLS_PER_SERVER:
                group.append(self._tool_entry(graph_tool_id, scores[graph_tool_id] / peak))
            if len(by_server) >= limit and all(len(g) >= 1 for g in by_server.values()):
                break
        paths = list(by_server)
        skill_peak = max([s for s in skill_scores if s > 0] or [1.0])
        candidates = [
            ("server", n, by_server[p][0]["relevance_score"]) for n, p in enumerate(paths)
        ]
        candidates += [
            ("skill", n, score / skill_peak) for n, score in enumerate(skill_scores) if score > 0
        ]
        picked = _distribute(candidates, limit)
        servers = [
            self._server_entry(
                paths[n],
                by_server[paths[n]][0]["relevance_score"],
                self._keyword_tools(paths[n], query, by_server[paths[n]]),
            )
            for kind, n, _ in picked
            if kind == "server"
        ]
        skills = [
            {k: v for k, v in self.skills[n].items() if k not in ("tool_ids", "allowed_tools")}
            | {"relevance_score": score, "similarity_score": skill_scores[n]}
            for kind, n, score in picked
            if kind == "skill"
        ]
        search_id = self.store.record(caller, vector, use_case_vector, terms) if self.store else ""
        return {
            "query": query,
            "search_mode": "hybrid",
            "servers": servers,
            "tools": tools,
            "agents": [],
            "skills": skills,
            "virtual_servers": [],
            "custom": [],
            "total_servers": len(servers),
            "total_tools": len(tools),
            "total_agents": 0,
            "total_skills": len(skills),
            "total_virtual_servers": 0,
            "total_custom": 0,
            "search_id": search_id,
            "worked_before": [],
        }

    def learn(self) -> dict[str, int]:
        """Learn every caller's closed searches from the audit log; return counts per caller."""
        if self.store is None:
            return {}
        import pymongo

        env = _env_values(self._args.env_file, "DOCUMENTDB_")
        client = pymongo.MongoClient(
            self._args.mongo_url,
            username=env["DOCUMENTDB_USERNAME"],
            password=env["DOCUMENTDB_PASSWORD"],
            authSource="admin",
        )
        database = client[env.get("DOCUMENTDB_DATABASE", "mcp_registry")]
        audit = database[f"{AUDIT_COLLECTION}_{env.get('DOCUMENTDB_NAMESPACE', 'default')}"]
        now = datetime.now(UTC)
        counts = {}
        for caller in sorted(self.store.callers()):
            oldest = self.store.oldest_open(caller)
            if oldest is None:
                continue
            query = {
                "log_type": MCP_ACCESS_LOG_TYPE,
                "identity.username": caller,
                "mcp_request.method": TOOLS_CALL_METHOD,
                "mcp_response.status": SUCCESS_STATUS,
                "timestamp": {"$gte": learn_window(oldest).replace(tzinfo=None), "$lte": now},
            }
            calls = []
            for doc in audit.find(query).sort("timestamp", 1):
                path = (doc.get("mcp_server") or {}).get("path")
                tool = (doc.get("mcp_request") or {}).get("tool_name")
                if path and tool and path not in self._gateway_paths:
                    stamp = doc["timestamp"]
                    stamp = stamp.replace(tzinfo=UTC) if stamp.tzinfo is None else stamp
                    calls.append(Call(time=stamp, tool=ToolRef(route=str(path), tool=str(tool))))
            counts[caller] = self.store.learn(caller, calls, now)
        client.close()
        logger.info(f"Learned:\n{json.dumps(counts, indent=2)}")
        return counts


def _app(
    service: GraphService,
    registry_url: str,
    fixed_caller: str = "",
) -> FastAPI:
    app = FastAPI(title="Graph search (eval)")
    proxy = httpx.AsyncClient(timeout=REGISTRY_TIMEOUT_SECONDS)

    @app.post("/api/search/semantic")
    def semantic(request_body: dict[str, Any], request: Request) -> dict[str, Any]:
        started = time.perf_counter()
        caller = fixed_caller or _caller(request.headers)
        result = service.answer(caller, request_body)
        logger.info(f"search by {caller}: {(time.perf_counter() - started) * 1000:.0f} ms")
        return result

    @app.post("/api/graph/learn")
    def learn_now() -> dict[str, int]:
        return service.learn()

    @app.post("/api/graph/feedback")
    def feedback(request_body: dict[str, Any]) -> dict[str, Any]:
        if service.store is None:
            return {"recorded": False, "reason": "feedback is off"}
        solved = bool(request_body.get("solved"))
        return {"recorded": service.store.explicit(str(request_body.get("search_id")), solved)}

    @app.api_route("/{path:path}", methods=["GET", "POST", "PUT", "PATCH", "DELETE"])
    async def passthrough(path: str, request: Request) -> Response:
        headers = {k: v for k, v in request.headers.items() if k.lower() not in HOP_HEADERS}
        upstream = await proxy.request(
            request.method,
            f"{registry_url}/{path}",
            params=request.query_params,
            headers=headers,
            content=await request.body(),
        )
        out = {k: v for k, v in upstream.headers.items() if k.lower() not in HOP_HEADERS}
        return Response(upstream.content, status_code=upstream.status_code, headers=out)

    return app


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Serve graph search in the registry's search API shape (eval only)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--extraction", type=Path, required=True)
    parser.add_argument("--mode", choices=["pruned", "full"], required=True)
    parser.add_argument("--feedback", action="store_true", help="Learn from feedback")
    parser.add_argument("--state-dir", type=Path, required=True)
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--registry-url", default=DEFAULT_REGISTRY_URL)
    parser.add_argument(
        "--admin-credentials",
        type=Path,
        default=Path("../brain-eval/.oauth-tokens/admin-bot.json"),
    )
    parser.add_argument("--env-file", type=Path, default=Path("../brain-eval/.env"))
    parser.add_argument("--mongo-url", default=DEFAULT_MONGO_URL)
    parser.add_argument("--gateway-paths", default=DEFAULT_GATEWAY_PATHS)
    parser.add_argument(
        "--caller",
        default="",
        help=(
            "Attribute every search to this username. The auth server relays the "
            "caller's token only to the built-in gateway server, so a gateway copy "
            "searches with its own M2M token; each graph setup then has one caller."
        ),
    )
    return parser.parse_args()


def main() -> int:
    """Load the graph and serve it."""
    args = _parse_args()
    logger.info(f"Configuration: mode={args.mode} feedback={args.feedback} port={args.port}")
    started = time.perf_counter()
    service = GraphService(args)
    logger.info(f"Ready in {time.perf_counter() - started:.1f} s")
    uvicorn.run(
        _app(service, args.registry_url.rstrip("/"), args.caller),
        host=args.host,
        port=args.port,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())

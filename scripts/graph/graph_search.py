"""Graph search over an extracted ontology, for the gate (step 3 of the plan).

Answers in the shape the brain-eval harness expects from the registry's
``semantic_search`` (``tools`` with ``server_path`` and ``tool_name``,
``servers`` and ``skills`` with ``path``), so the same lookups, metrics and
report format score both searches.

Scoring follows SING with every weight fixed at 1 before any run, because the
lookups are the test and must not be tuned on:

- tool: its own text, its closest action, and its server's context (the
  server's text, system, capabilities and domain);
- server: its text, its closest capability or system, and its best tool;
- skill: its text and its closest action.

All vectors come from the local embedding model through Ollama and are cached.
Graph walks beyond one hop (Personalized PageRank, learned use cases) come later.

Two switches, fixed per run (plan, next steps 2 and 3):

- ``use_concepts``: the full graph adds a server's extracted system,
  capabilities and domain to its context; the pruned graph uses the server's
  own text only.
- ``scope_rule``: prefer the main instance unless the query names a scope. A
  tool on a copy that is not the main instance (a region, a business unit, a
  sandbox, a legacy archive) never outranks the same tool on its system's main
  instance, unless the query names the copy's scope.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from types import SimpleNamespace

import numpy as np

from graph.snapshot import Snapshot

Embed = Callable[[list[str]], dict[str, list[float]]]

WEIGHT_TEXT: float = 1.0
WEIGHT_ACTION: float = 1.0
WEIGHT_CONTEXT: float = 1.0
# A copy is placed just below its main instance, never by a tuned margin.
SCOPE_MARGIN: float = 1e-6
SCOPE_STOPWORDS: frozenset[str] = frozenset(
    {"the", "and", "for", "only", "main", "instance", "copy", "server", "data"}
)
_WORD = re.compile(r"[a-z0-9]+")


def _best(
    labels: list[str],
    sim: dict[str, float],
) -> float:
    return max((sim[label] for label in labels), default=0.0)


def _normalized(
    matrix: np.ndarray,
) -> np.ndarray:
    norms = np.linalg.norm(matrix, axis=1, keepdims=True)
    return matrix / np.where(norms == 0, 1.0, norms)


@dataclass
class _ToolEntry:
    tool_id: str
    server_id: str
    name: str
    text: str
    actions: list[str]


@dataclass
class _ServerEntry:
    server_id: str
    text: str
    concepts: list[str] = field(default_factory=list)
    system: str = ""
    is_main: bool = True
    scope_words: frozenset[str] = frozenset()


def _words(
    text: str,
) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _scope_words(
    scope: str,
) -> frozenset[str]:
    return frozenset(w for w in _words(scope) if len(w) >= 3 and w not in SCOPE_STOPWORDS)


@dataclass
class _SkillEntry:
    skill_id: str
    text: str
    actions: list[str]


class GraphSearch:
    """Search tools, servers and skills by text, extracted actions and server context."""

    def __init__(
        self,
        snapshot: Snapshot,
        extraction: dict,
        embed: Embed,
        use_concepts: bool = True,
        scope_rule: bool = False,
    ) -> None:
        self._embed = embed
        self._use_concepts = use_concepts
        self._scope_rule = scope_rule
        self.tools: list[_ToolEntry] = []
        self.servers: dict[str, _ServerEntry] = {}
        self.skills: list[_SkillEntry] = []
        for server in snapshot.servers:
            found = extraction["servers"].get(server.id)
            if found is None:
                continue
            concepts = [found["system"].lower(), found["domain"], *found["capabilities"]]
            if not use_concepts:
                concepts = []
            text = f"{server.title}: {server.description}"
            self.servers[server.id] = _ServerEntry(
                server.id,
                text,
                concepts,
                system=found["system"].lower(),
                is_main=bool(found.get("is_main_instance", True)),
                scope_words=_scope_words(str(found.get("scope", ""))),
            )
            by_name = {tool["tool_name"]: tool for tool in found["tools"]}
            for tool in server.tools:
                self.tools.append(
                    _ToolEntry(
                        tool.id,
                        server.id,
                        tool.name,
                        f"{tool.name}: {tool.description}",
                        by_name[tool.name]["actions"],
                    )
                )
        for skill in snapshot.skills:
            found = extraction["skills"].get(skill.id)
            if found is not None:
                text = f"{skill.name}: {skill.description}"
                self.skills.append(_SkillEntry(skill.id, text, found["actions"]))
        vectors = embed(self._all_texts())
        self._labels = sorted(vectors)
        self._matrix = _normalized(np.array([vectors[label] for label in self._labels]))

    def _all_texts(self) -> list[str]:
        texts: set[str] = set()
        for tool in self.tools:
            texts.add(tool.text)
            texts.update(tool.actions)
        for server in self.servers.values():
            texts.add(server.text)
            texts.update(server.concepts)
        for skill in self.skills:
            texts.add(skill.text)
            texts.update(skill.actions)
        return sorted(texts)

    def _server_context(self, sim: dict[str, float]) -> dict[str, float]:
        context = {}
        for server in self.servers.values():
            context[server.server_id] = sim[server.text] + _best(server.concepts, sim)
        return context

    def _apply_scope_rule(self, scores: dict[str, float], query: str) -> dict[str, float]:
        """Keep each copy just below its main instance's same tool unless its scope is named."""
        named = _words(query)
        mains: dict[tuple[str, str], float] = {}
        for tool in self.tools:
            server = self.servers[tool.server_id]
            if server.is_main and server.system:
                key = (server.system, tool.name)
                mains[key] = max(mains.get(key, float("-inf")), scores[tool.tool_id])
        for tool in self.tools:
            server = self.servers[tool.server_id]
            key = (server.system, tool.name)
            if server.is_main or key not in mains or server.scope_words & named:
                continue
            scores[tool.tool_id] = min(scores[tool.tool_id], mains[key] - SCOPE_MARGIN)
        return scores

    def _tool_scores(self, sim: dict[str, float], context: dict[str, float]) -> dict[str, float]:
        scores = {}
        for tool in self.tools:
            scores[tool.tool_id] = (
                WEIGHT_TEXT * sim[tool.text]
                + WEIGHT_ACTION * _best(tool.actions, sim)
                + WEIGHT_CONTEXT * context[tool.server_id] / 2
            )
        return scores

    def _similarities(self, query: str) -> dict[str, float]:
        vector = _normalized(np.array([self._embed([query])[query]]))[0]
        return dict(zip(self._labels, (self._matrix @ vector).tolist(), strict=True))

    def score_tools(self, query: str) -> dict[str, float]:
        """Return every tool's score for one query, by tool id."""
        sim = self._similarities(query)
        scores = self._tool_scores(sim, self._server_context(sim))
        return self._apply_scope_rule(scores, query) if self._scope_rule else scores

    def search(
        self,
        query: str,
        entity_types: list[str] | None = None,
        max_results: int = 10,
    ) -> SimpleNamespace:
        """Return ranked tools, servers and skills for one query."""
        types = set(entity_types or ["mcp_server", "tool", "skill"])
        sim = self._similarities(query)
        context = self._server_context(sim)
        tool_scores = self._tool_scores(sim, context)
        if self._scope_rule:
            tool_scores = self._apply_scope_rule(tool_scores, query)
        response = SimpleNamespace(tools=[], servers=[], skills=[])
        if "tool" in types:
            by_id = {tool.tool_id: tool for tool in self.tools}
            for tool_id in sorted(tool_scores, key=lambda t: -tool_scores[t])[:max_results]:
                tool = by_id[tool_id]
                response.tools.append(
                    SimpleNamespace(server_path=tool.server_id, tool_name=tool.name)
                )
        if "mcp_server" in types:
            best_tool: dict[str, float] = {}
            for tool in self.tools:
                score = tool_scores[tool.tool_id]
                best_tool[tool.server_id] = max(best_tool.get(tool.server_id, 0.0), score)
            server_scores = {sid: context[sid] + best_tool.get(sid, 0.0) for sid in context}
            for server_id in sorted(server_scores, key=lambda s: -server_scores[s])[:max_results]:
                response.servers.append(SimpleNamespace(path=server_id))
        if "skill" in types:
            skill_scores = {
                skill.skill_id: sim[skill.text] + _best(skill.actions, sim) for skill in self.skills
            }
            for skill_id in sorted(skill_scores, key=lambda s: -skill_scores[s])[:max_results]:
                response.skills.append(SimpleNamespace(path=skill_id))
        return response


class GraphSearchClient:
    """Adapter with the one method the brain-eval harness calls."""

    def __init__(self, search: GraphSearch) -> None:
        self._search = search

    def semantic_search(
        self,
        query: str,
        entity_types: list[str] | None = None,
        max_results: int = 10,
    ) -> SimpleNamespace:
        return self._search.search(query, entity_types, max_results)

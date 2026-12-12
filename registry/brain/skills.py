"""Links from a skill's steps to tools. No I/O.

A skill says what to do in prose and names no tools, so an agent that reads one
still has to find a tool for each step (eval finding 62). The registry links
them in two ways:

- From search: each clause of the skill, after the skill's description, goes
  through the registry's own tool search, and the top tool is that step's tool.
- From use: the tools a caller called after reading the skill, until an idle
  gap, the end of the report window, or their next skill read. The caller's own
  reads give tools for them alone; with sharing on, tools enough other callers
  used are offered too.
"""

import hashlib
import re
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime

from .learning import Call
from .schemas import SharedSkillTool, SkillLinks, SkillRead, ToolRef

MIN_STEP_WORDS: int = 3
_NUMBERED = re.compile(r"(^|\s)\d+\.\s+")
_SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
_CLAUSE_BREAK = re.compile(r",\s*(?:and\s+|then\s+)?|;\s*|\s+then\s+")
_FRONTMATTER = re.compile(r"\A---\s*\n.*?\n---\s*\n", re.DOTALL)


@dataclass(frozen=True)
class AuditRead:
    """One successful SKILL.md read by the caller, from the audit records."""

    request_id: str
    skill_path: str
    time: datetime


def _key(
    ref: ToolRef,
) -> tuple[str, str]:
    return (ref.route, ref.tool)


def content_hash(
    text: str,
) -> str:
    """SHA-256 of a skill's text, so links are made again when the skill changes."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def skill_steps(
    body: str,
    max_steps: int,
) -> list[str]:
    """Split a SKILL.md into its steps: clauses split on commas, semicolons and 'then'.

    Frontmatter, headings, list markers and step numbers are dropped, and so are
    clauses under MIN_STEP_WORDS words. At most ``max_steps`` are returned.
    """
    body = _FRONTMATTER.sub("", body)
    lines = [line.strip().lstrip("-* ") for line in body.splitlines()]
    text = _NUMBERED.sub(" ", " ".join(line for line in lines if line and not line.startswith("#")))
    steps: list[str] = []
    for sentence in _SENTENCE_END.split(text):
        for clause in _CLAUSE_BREAK.split(sentence):
            clause = clause.strip(" .")
            if len(clause.split()) >= MIN_STEP_WORDS:
                steps.append(clause)
    return steps[:max_steps]


def reads_with_calls(
    reads: list[AuditRead],
    calls: list[Call],
    idle_seconds: float,
    window_seconds: float,
    now: datetime,
) -> list[tuple[AuditRead, list[ToolRef]]]:
    """Each read whose run of calls has closed, with the calls that followed it.

    A read keeps the calls after it until the next read, an idle gap longer than
    ``idle_seconds``, or ``window_seconds`` after the read. A read still within
    its idle gap at ``now`` is left out, to be learned in a later pass.
    """
    reads = sorted(reads, key=lambda read: read.time)
    calls = sorted(calls, key=lambda call: call.time)
    out: list[tuple[AuditRead, list[ToolRef]]] = []
    for index, read in enumerate(reads):
        stop = reads[index + 1].time if index + 1 < len(reads) else None
        previous = read.time
        used: list[ToolRef] = []
        closed = stop is not None
        for call in calls:
            if call.time < read.time:
                continue
            if stop is not None and call.time >= stop:
                break
            gap = (call.time - previous).total_seconds()
            if gap > idle_seconds or (call.time - read.time).total_seconds() > window_seconds:
                closed = True
                break
            used.append(call.tool)
            previous = call.time
        idle = (now - previous).total_seconds()
        if closed or idle > idle_seconds or (now - read.time).total_seconds() > window_seconds:
            out.append((read, used))
    return out


def tools_used_with(
    reads: list[SkillRead],
    caller: str,
    min_share: float,
    min_users: int,
    include_shared: bool,
) -> tuple[list[ToolRef], list[SharedSkillTool]]:
    """Tools used after reading one skill: the caller's own, and other callers' pooled.

    Own: tools in at least ``min_share`` of the caller's reads, most used first.
    Shared: tools used by at least ``min_users`` other callers and in at least
    ``min_share`` of their reads, most used first; only when ``include_shared``.
    """
    own_reads = [read for read in reads if read.caller == caller]
    others = [read for read in reads if read.caller != caller]
    own_counts: dict[tuple[str, str], int] = defaultdict(int)
    for read in own_reads:
        for key in {_key(ref) for ref in read.tools}:
            own_counts[key] += 1
    own = [
        ToolRef(route=route, tool=tool)
        for (route, tool), count in sorted(own_counts.items(), key=lambda item: -item[1])
        if count / len(own_reads) >= min_share
    ]
    if not include_shared or not others:
        return own, []
    users: dict[tuple[str, str], set[str]] = defaultdict(set)
    counts: dict[tuple[str, str], int] = defaultdict(int)
    for read in others:
        for key in {_key(ref) for ref in read.tools}:
            users[key].add(read.caller)
            counts[key] += 1
    own_keys = {_key(ref) for ref in own}
    shared = [
        SharedSkillTool(route=route, tool=tool, users=len(users[(route, tool)]))
        for (route, tool), count in sorted(counts.items(), key=lambda item: -item[1])
        if len(users[(route, tool)]) >= min_users
        and count / len(others) >= min_share
        and (route, tool) not in own_keys
    ]
    return own, shared


def best_skill(
    tools: list[ToolRef],
    links: list[SkillLinks],
    min_cover: int,
) -> tuple[str, int] | None:
    """The skill whose steps use the most of these tools, if it uses at least ``min_cover``."""
    wanted = {_key(ref) for ref in tools}
    best: tuple[str, int] | None = None
    for skill in links:
        covered = len(wanted & {_key(step.tool) for step in skill.steps if step.tool})
        if covered >= min_cover and (best is None or covered > best[1]):
            best = (skill.skill_path, covered)
    return best

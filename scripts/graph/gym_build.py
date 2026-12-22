#!/usr/bin/env python3
"""Turn EnterpriseOps-Gym policies into skills, split its tasks and add its servers to the corpus.

Plan: ``eval_docs/kg-ontology-search/context-graph-plan.md``. No model is used and no
skill is edited by hand: the wording is the policy's own.

Usage:
    uv run python scripts/graph/gym_build.py --tools PATH_TO_TOOLS_JSON
"""

import argparse
import collections
import difflib
import hashlib
import itertools
import json
import logging
import re
from pathlib import Path

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

GRAPH_DIR: Path = Path(__file__).resolve().parents[2] / ".scratchpad" / "graph"
GYM_DIR: Path = GRAPH_DIR / "data" / "enterpriseops-gym"
DEPARTMENTS: dict[str, str] = {
    "hr": "HR",
    "itsm": "IT support",
    "csm": "Customer service",
    "teams": "Microsoft Teams",
}
# The registry's security scan switched the Teams server off, so its tasks are left out.
SCAN_FAILED: set[str] = {"teams"}
# Faulty tasks (finding 29), by the last part of the task id.
FAULTY: set[str] = {"a40b1f4e", "fce76046", "47b48a98", "47076c15", "6aab00b8", "e5dcfa22"}
SAME_POLICY: float = 0.95
PILOT_TASKS: int = 10
MAX_PLAIN_HEADING: int = 40
MAX_DESCRIPTION: int = 300
# Sections that hold rules for every procedure, not a procedure of their own.
SHARED_SECTION = re.compile(
    r"general|role|admin|agent|manager|employee|owner|member$|guest|organizer|validation|error|"
    r"integrity checks|predefined|free form|security|service.level|violation|audit|logging|"
    r"timelines|compliance|allowed for these|portal user|naming conventions",
    re.IGNORECASE,
)

VALUES_SECTION = re.compile(r"predefined|enum|allowed values|valid values", re.IGNORECASE)


def _heading(line: str) -> str | None:
    """Return the heading text of a line, or None. Policies use # marks or short bare lines."""
    marked = re.match(r"^#{1,4}\s+(.*)$", line)
    text = (marked.group(1) if marked else line).strip().strip("*").strip()
    if marked:
        return re.sub(r"^[\d.]+\s*", "", text).strip("* ")
    if line.startswith(("*", "-", "|", " ")) or len(text) > MAX_PLAIN_HEADING:
        return None
    return text if text and text[-1] not in ".:,;`" and text[0].isupper() else None


def _sections(policy: str) -> list[tuple[str, str]]:
    """Split a policy at its own headings, keeping every line in order."""
    marked = bool(re.search(r"^#{2,4}\s", policy, re.MULTILINE))
    out: list[tuple[str, list[str]]] = [("General", [])]
    for line in policy.splitlines():
        heading = _heading(line) if line.startswith("#") or not marked else None
        if heading:
            out.append((heading, []))
        elif line.strip() and line.strip() != "---":
            out[-1][1].append(line.rstrip())
    return [(title, "\n".join(body)) for title, body in out]


def build_skills(domain: str, policy: str) -> list[dict]:
    """One skill per procedure, plus one holding the rules that apply to all of them."""
    department = DEPARTMENTS[domain]
    shared_name = f"{domain}-general-rules"
    shared, skills = [], []
    in_values = False
    for title, body in _sections(policy):
        # Lists of allowed values sit under their own heading and are not procedures.
        in_values = in_values or bool(VALUES_SECTION.search(title))
        if not body:
            continue
        if (
            in_values
            or title == "General"
            or SHARED_SECTION.search(title)
            or title.lower().endswith("policy")
        ):
            shared.append(f"## {title}\n{body}")
            continue
        slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
        plain = " ".join(re.sub(r"[*`|#]", " ", body).split())
        skills.append(
            {
                "name": f"{domain}-{slug}"[:64].strip("-"),
                "domain": domain,
                "description": f"{department} procedure: {title}. {plain}"[:MAX_DESCRIPTION],
                "content": f"# {department}: {title}\n\n{body}\n\nAlso follow the skill {shared_name}.",
            }
        )
    skills.append(
        {
            "name": shared_name,
            "domain": domain,
            "description": f"{department}: general rules, roles, checks and allowed values "
            f"that apply to every {department} procedure.",
            "content": f"# {department}: general rules\n\n" + "\n\n".join(shared),
        }
    )
    return skills


def _main_policy(tasks: list[dict]) -> tuple[str, list[dict]]:
    """Return the most common policy text and the tasks that follow it or a near-identical one."""
    policy = collections.Counter(t["system_prompt"] for t in tasks).most_common(1)[0][0]
    words = policy.split()
    same = {
        text: difflib.SequenceMatcher(None, words, text.split(), autojunk=False).ratio()
        >= SAME_POLICY
        for text in {t["system_prompt"] for t in tasks}
    }
    return policy, [t for t in tasks if same[t["system_prompt"]]]


def split_tasks(tasks: list[dict]) -> dict[str, list[str]]:
    """Half past work, half test, by hash within each domain; the pilot comes from the test half."""
    order = sorted(tasks, key=lambda t: hashlib.sha256(t["task_id"].encode()).hexdigest())
    domain_of = {t["task_id"]: t["domain"] for t in tasks}
    past, test = [], []
    for domain in DEPARTMENTS:
        ids = [t["task_id"] for t in order if t["domain"] == domain]
        past += ids[: len(ids) // 2]
        test += ids[len(ids) // 2 :]
    # Take the pilot from each domain in turn, so that every domain is in it.
    by_domain = [[i for i in test if domain_of[i] == d] for d in DEPARTMENTS]
    turns = [i for group in itertools.zip_longest(*by_domain) for i in group if i]
    return {"past": past, "pilot": turns[:PILOT_TASKS], "test": turns[PILOT_TASKS:]}


def _write_skill_files(skills: list[dict]) -> None:
    """Write one SKILL.md per skill, ready to publish for the registry to read."""
    for skill in skills:
        folder = GYM_DIR / "skills" / skill["name"]
        folder.mkdir(parents=True, exist_ok=True)
        description = json.dumps(skill["description"], ensure_ascii=False)
        (folder / "SKILL.md").write_text(
            f"---\nname: {skill['name']}\ndescription: {description}\n---\n\n{skill['content']}\n",
            encoding="utf-8",
            newline="\n",
        )


def _corpus_server(domain: str, tools: list[dict]) -> dict:
    name = f"gym-{domain}"
    return {
        "id": f"/{name}",
        "name": name,
        "title": DEPARTMENTS[domain],
        "description": f"{DEPARTMENTS[domain]} system",
        "tags": [],
        "domain": "real",
        "item_noun": "record",
        "padding": True,
        "reply": "text",
        "tools": [
            {
                "id": f"{name}/{t['name']}",
                "name": t["name"],
                "description": t.get("description") or "",
                "input_schema": t["inputSchema"],
                "read_only": False,
            }
            for t in tools
        ],
    }


def main() -> None:
    """Write skills, split and corpus next to the downloaded benchmark."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tools", type=Path, required=True)
    parser.add_argument("--corpus", type=Path, default=GRAPH_DIR / "atlas" / "corpus-real.json")
    args = parser.parse_args()
    tasks = json.loads((GYM_DIR / "tasks" / "tasks.json").read_text(encoding="utf-8"))
    tools = json.loads(args.tools.read_text(encoding="utf-8"))
    skills, pool = [], []
    for domain in DEPARTMENTS:
        mine = [t for t in tasks if t["domain"] == domain and t["task_id"][-8:] not in FAULTY]
        policy, kept = _main_policy(mine)
        skills += build_skills(domain, policy)
        pool += kept if domain not in SCAN_FAILED else []
    split = split_tasks(pool)
    corpus = json.loads(args.corpus.read_text(encoding="utf-8"))
    corpus["servers"] += [_corpus_server(domain, tools[domain]) for domain in DEPARTMENTS]
    _write_skill_files(skills)
    for name, data in (("skills", skills), ("split", split), ("corpus", corpus)):
        (GYM_DIR / f"{name}.json").write_text(json.dumps(data), encoding="utf-8")
    logger.info(
        f"pool {len(pool)}; { ({k: len(v) for k, v in split.items()}) }; skills {len(skills)}"
    )


if __name__ == "__main__":
    main()

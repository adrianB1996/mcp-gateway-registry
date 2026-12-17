#!/usr/bin/env python3
"""Write skills for AppWorld's apps from their API docs, with a local model.

A skill here is what a team would write once for an app it uses: a name, a
"Use when..." description, the APIs it uses (``allowed-tools``, as
``aw-<app>/<api>``, the corpus's server names) and short steps. The model sees
one app's API list at a time and nothing else: no task, split or test, so the
skills cannot be fitted to the benchmark. Each skill may also use the
supervisor app's APIs, since every app's login needs a password from it.

Skills come from AppWorld's protected docs, so they are written to the
git-ignored scratchpad and served to the registry from there, never pushed.

Usage:
    uv run python scripts/graph/appworld_skills.py \\
        --corpus .scratchpad/appworld/corpus-real-appworld.json \\
        --output-dir .scratchpad/appworld/skills
"""

import argparse
import json
import logging
import re
import sys
import time
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, Field, ValidationError

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s,p%(process)s,{%(filename)s:%(lineno)d},%(levelname)s,%(message)s",
)
logger = logging.getLogger(__name__)

DEFAULT_MODEL: str = "gemma4:12b"
DEFAULT_OLLAMA_URL: str = "http://127.0.0.1:11434"
SERVER_PREFIX: str = "aw-"
SUPERVISOR: str = "aw-supervisor"
SKILLS_PER_APP: int = 4
MAX_ATTEMPTS: int = 3
CONTEXT_TOKENS: int = 16384
REQUEST_TIMEOUT_SECONDS: float = 600.0
NAME_PATTERN: re.Pattern[str] = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
INSTRUCTIONS: str = (
    "You write skills for a team's AI assistant. A skill is a short, reusable "
    "procedure for one common job a person does with an app, using that app's APIs. "
    "Write skills a careful engineer would write from the API reference alone. "
    "Each skill has: a kebab-case name; a description that starts with 'Use when' "
    "and says which jobs it covers; the exact API names it uses, in order; and 3 "
    "to 8 short imperative steps. Every app API needs an access token from the "
    "app's login API, whose password comes from the supervisor app's "
    "show_account_passwords API. Use only API names from the lists given."
)


class Skill(BaseModel):
    """One skill as the model writes it."""

    name: str = Field(min_length=3, max_length=64)
    description: str = Field(min_length=20, max_length=400)
    apis: list[str] = Field(min_length=1, max_length=10)
    steps: list[str] = Field(min_length=3, max_length=8)


class SkillSet(BaseModel):
    """The model's reply for one app."""

    skills: list[Skill]


def _api_list(
    server: dict[str, Any],
) -> str:
    lines = []
    for tool in server["tools"]:
        params = ", ".join(sorted((tool["input_schema"].get("properties") or {}).keys()))
        lines.append(f"- {tool['name']}({params}): {tool['description']}")
    return "\n".join(lines)


def _prompt(
    server: dict[str, Any],
    supervisor: dict[str, Any],
) -> str:
    return (
        f"App: {server['title']} ({server['description']})\n"
        f"Its APIs:\n{_api_list(server)}\n\n"
        f"Supervisor app APIs:\n{_api_list(supervisor)}\n\n"
        f"Write {SKILLS_PER_APP} skills for the most common jobs with the {server['title']} app."
    )


def check(
    reply: SkillSet,
    server: dict[str, Any],
    supervisor: dict[str, Any],
) -> list[dict[str, Any]]:
    """Turn a reply into skills, or raise ValueError naming what is wrong."""
    own = {tool["name"] for tool in server["tools"]}
    helper = {tool["name"] for tool in supervisor["tools"]}
    skills = []
    for skill in reply.skills:
        name = skill.name.strip().lower()
        if not NAME_PATTERN.match(name):
            raise ValueError(f"name '{skill.name}' is not kebab-case")
        tools = []
        for api in skill.apis:
            api = api.split("__")[-1].split(".")[-1].strip()
            if api in own:
                tools.append(f"{server['name']}/{api}")
            elif api in helper:
                tools.append(f"{SUPERVISOR}/{api}")
            else:
                raise ValueError(f"skill {name} names unknown API '{api}'")
        skills.append(
            {
                "name": f"{server['name'].removeprefix(SERVER_PREFIX).replace('_', '-')}-{name}",
                "description": skill.description.strip(),
                "tools": list(dict.fromkeys(tools)),
                "steps": [step.strip() for step in skill.steps],
            }
        )
    if len(skills) != SKILLS_PER_APP:
        raise ValueError(f"wrote {len(skills)} skills, not {SKILLS_PER_APP}")
    return skills


def _ask(
    http: httpx.Client,
    model: str,
    prompt: str,
) -> SkillSet:
    response = http.post(
        "/api/chat",
        json={
            "model": model,
            "stream": False,
            "think": False,
            "format": SkillSet.model_json_schema(),
            "options": {"temperature": 0, "num_ctx": CONTEXT_TOKENS},
            "messages": [
                {"role": "system", "content": INSTRUCTIONS},
                {"role": "user", "content": prompt},
            ],
        },
    )
    response.raise_for_status()
    return SkillSet.model_validate_json(response.json()["message"]["content"])


def write_skill(
    output_dir: Path,
    skill: dict[str, Any],
) -> None:
    """Write one SKILL.md in the usual form."""
    folder = output_dir / skill["name"]
    folder.mkdir(parents=True, exist_ok=True)
    tools = "\n".join(f"  - {tool}" for tool in skill["tools"])
    steps = "\n".join(f"{n}. {step}" for n, step in enumerate(skill["steps"], 1))
    text = (
        f"---\nname: {skill['name']}\ndescription: {json.dumps(skill['description'])}\n"
        f"allowed-tools:\n{tools}\n---\n\n# {skill['name']}\n\n{steps}\n"
    )
    (folder / "SKILL.md").write_text(text, encoding="utf-8")


def _skills_for(
    http: httpx.Client,
    model: str,
    server: dict[str, Any],
    supervisor: dict[str, Any],
) -> list[dict[str, Any]]:
    prompt = _prompt(server, supervisor)
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            return check(_ask(http, model, prompt), server, supervisor)
        except (ValidationError, ValueError) as error:
            logger.warning(f"{server['name']} attempt {attempt}: {error}")
            prompt = f"{_prompt(server, supervisor)}\n\nYour last reply was rejected: {error}"
    raise ValueError(f"No valid skills for {server['name']} after {MAX_ATTEMPTS} attempts")


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Write AppWorld app skills from API docs with a local model",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--corpus", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--ollama-url", default=DEFAULT_OLLAMA_URL)
    return parser.parse_args()


def main() -> int:
    """Write every app's skills and a skills.json index."""
    args = _parse_args()
    corpus = json.loads(args.corpus.read_text(encoding="utf-8"))
    apps = [s for s in corpus["servers"] if s["name"].startswith(SERVER_PREFIX)]
    supervisor = next(s for s in apps if s["name"] == SUPERVISOR)
    started = time.time()
    skills = []
    with httpx.Client(base_url=args.ollama_url, timeout=REQUEST_TIMEOUT_SECONDS) as http:
        for server in apps:
            if server["name"] == SUPERVISOR:
                continue
            written = _skills_for(http, args.model, server, supervisor)
            for skill in written:
                write_skill(args.output_dir, skill)
            skills += written
            logger.info(f"{server['name']}: {[s['name'] for s in written]}")
    (args.output_dir / "skills.json").write_text(json.dumps(skills, indent=1), encoding="utf-8")
    logger.info(f"Wrote {len(skills)} skills in {time.time() - started:.0f} s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Write skills from past jobs, then read them back into graph links.

Two passes over a local model, kept apart on purpose:

- the writer sees a few past questions and the tools they used, and writes one skill;
- the reader sees only the finished skill text, as a registry would, and lists its actions,
  inputs, outputs and the tools it names. The graph is built from the reader's answers.

Neither pass sees a test question. The design is fixed in
``eval_docs/kg-ontology-search/toolret-plan.md``.

Example usage:
    uv run python scripts/graph/past_skills.py --jobs jobs.json --output skills.json
"""

import argparse
import json
import logging
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from pathlib import Path

from pydantic import BaseModel, Field

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
if str(_SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(_SCRIPTS_DIR))

from graph.build_ontology import (  # noqa: E402
    DEFAULT_CACHE_DIR,
    DEFAULT_MODEL,
    DEFAULT_OLLAMA_URL,
    SKILL_INSTRUCTIONS,
    ExtractionError,
    OllamaClient,
    _extract,
    _trim,
    skill_prompt,
)
from graph.snapshot import SnapshotSkill  # noqa: E402
from registry.graph.models import SkillExtraction  # noqa: E402

logger = logging.getLogger(__name__)

MAX_REQUESTS: int = 5
MAX_REQUEST_CHARS: int = 400
MAX_TOOL_CHARS: int = 300
LOG_EVERY: int = 100

WRITER_INSTRUCTIONS: str = """You write one skill for an assistant, from past requests that were
all solved with the same tools.
Return JSON only, matching the schema.
- name: a short kebab-case name for the kind of job.
- description: one or two sentences starting "Use when", saying what the user wants in general.
  Leave out names, dates and numbers that belong to a single request.
- steps: what to do, in order. Each step has a short instruction and the one tool it uses.
  Use every tool listed at least once, with its name exactly as given."""


class SkillStep(BaseModel):
    """One step of a skill."""

    instruction: str = Field(min_length=1, max_length=400)
    tool: str


class WrittenSkill(BaseModel):
    """A skill as the writer returns it."""

    name: str = Field(min_length=1, max_length=80)
    description: str = Field(min_length=1, max_length=600)
    steps: list[SkillStep] = Field(min_length=1, max_length=20)


def _writer_prompt(
    job: dict,
) -> str:
    """Render the past requests and the tools for one skill."""
    lines = ["Past requests:"]
    lines += [f"- {_trim(text, MAX_REQUEST_CHARS)}" for text in job["requests"][:MAX_REQUESTS]]
    lines.append("Tools:")
    for tool in job["tools"]:
        params = ", ".join(tool["parameters"])
        lines.append(f"- {tool['name']}({params}): {_trim(tool['description'], MAX_TOOL_CHARS)}")
    return "\n".join(lines)


def _check_tools(
    names: set[str],
    reply: WrittenSkill,
) -> None:
    """Raise ValueError unless the steps use exactly the job's tools."""
    used = {step.tool for step in reply.steps}
    if used != names:
        raise ValueError(f"missing {sorted(names - used)}, unknown {sorted(used - names)}")


def _body(
    skill: WrittenSkill,
) -> str:
    """Render the steps as the text of a SKILL.md file."""
    return "\n".join(
        f"{number}. {step.instruction} (tool: `{step.tool}`)"
        for number, step in enumerate(skill.steps, start=1)
    )


def _make_skill(
    client: OllamaClient,
    cache_dir: Path,
    job: dict,
) -> dict | None:
    """Write one skill and read it back; None if the model gives no valid reply."""
    names = {tool["name"] for tool in job["tools"]}
    schema = WrittenSkill.model_json_schema()
    schema["$defs"]["SkillStep"]["properties"]["tool"]["enum"] = sorted(names)
    try:
        skill, _ = _extract(
            client,
            cache_dir,
            "past-skill-v1",
            WRITER_INSTRUCTIONS,
            _writer_prompt(job),
            WrittenSkill,
            check=partial(_check_tools, names),
            schema=schema,
        )
        name = re.sub(r"[^a-z0-9]+", "-", skill.name.lower()).strip("-")
        text = SnapshotSkill(
            id=job["id"], name=name, description=skill.description, body=_body(skill)
        )
        read, _ = _extract(
            client, cache_dir, "skill", SKILL_INSTRUCTIONS, skill_prompt(text), SkillExtraction
        )
    except ExtractionError as e:
        logger.error(f"{job['id']}: {e}")
        return None
    return {
        "id": job["id"],
        "name": name,
        "description": skill.description,
        "body": text.body,
        "read": read.model_dump(mode="json"),
    }


def main() -> None:
    """Make a skill for every job and write them in the jobs' order."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")
    logging.getLogger("httpx").setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, required=True, help="Past jobs to write skills from")
    parser.add_argument("--output", type=Path, required=True, help="Where to write the skills")
    parser.add_argument("--limit", type=int, default=0, help="Only the first N jobs (default: all)")
    parser.add_argument("--workers", type=int, default=1, help="Requests at once (default: 1)")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    args = parser.parse_args()

    jobs = json.loads(args.jobs.read_text(encoding="utf-8"))
    jobs = jobs[: args.limit] if args.limit else jobs
    client = OllamaClient(args.model, DEFAULT_OLLAMA_URL)
    started, skills = time.time(), []
    with ThreadPoolExecutor(args.workers) as pool:
        for done, skill in enumerate(
            pool.map(partial(_make_skill, client, DEFAULT_CACHE_DIR), jobs), start=1
        ):
            skills += [skill] if skill else []
            if done % LOG_EVERY == 0:
                logger.info(f"{done} of {len(jobs)}, {(time.time() - started) / done:.1f} s each")
    args.output.write_text(json.dumps(skills, indent=1) + "\n", encoding="utf-8")
    logger.info(f"Wrote {len(skills)} of {len(jobs)} skills in {time.time() - started:.0f} s")


if __name__ == "__main__":
    main()

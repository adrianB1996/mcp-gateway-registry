"""Shared use case test: which tasks each simulated colleague runs, and the newcomer's.

The test (design, Eval, "Another user's goal"; enterprise/README.md) has two
phases on the enterprise corpus:

- colleagues: each persona in ``personas.json`` runs its goals, one phrasing
  each. A goal's colleagues take its phrasings in turn (1, 2, 3, 1, ...), so
  they word it differently. Each persona is one eval caller.
- newcomer: one more caller, who never ran any goal, runs every goal once in
  its fourth phrasing, written for the newcomer and naming every step.

A task keeps its goal id and expected tools; its group is the persona (or
"newcomer"), so each persona's task is its own unit for the caller schedule
and the report shows who ran it.

Everything here is pure: no I/O.
"""

from collections import defaultdict

from pydantic import BaseModel, Field

from brain_eval.corpus import Corpus, Task
from brain_eval.rounds import goal_unit, interleave, phrasing_number

NEWCOMER: str = "newcomer"
COLLEAGUE_PHRASINGS: int = 3
NEWCOMER_PHRASING: int = 4


class PersonaPlan(BaseModel):
    """personas.json: who runs which goals, and the expected sharing groups."""

    description: str = ""
    min_users: int = Field(..., ge=1)
    personas: dict[str, list[str]] = Field(..., min_length=1)
    expected: dict[str, list[str]] = Field(default_factory=dict)
    precision_pairs: dict[str, str] = Field(default_factory=dict)


def _phrasings(
    corpus: Corpus,
) -> dict[str, dict[int, Task]]:
    by_goal: dict[str, dict[int, Task]] = defaultdict(dict)
    for task in corpus.tasks:
        by_goal[task.goal_id][phrasing_number(task)] = task
    return by_goal


def _as(
    task: Task,
    who: str,
) -> Task:
    return task.model_copy(update={"id": f"{task.id}-{who}", "group": who})


def colleague_tasks(
    corpus: Corpus,
    plan: PersonaPlan,
) -> tuple[list[Task], dict[str, int]]:
    """The colleagues' tasks, interleaved so callers take turns, and each unit's caller.

    Args:
        corpus: The enterprise corpus.
        plan: The persona plan; persona order sets the caller index.

    Returns:
        The tasks and a map from task unit to caller index (persona order, from 0).

    Raises:
        ValueError: A persona names a goal the corpus lacks, or a goal has too few phrasings.
    """
    by_goal = _phrasings(corpus)
    taken: dict[str, int] = defaultdict(int)
    tasks: list[Task] = []
    caller_of: dict[str, int] = {}
    for index, (persona, goals) in enumerate(plan.personas.items()):
        for goal in goals:
            if goal not in by_goal:
                raise ValueError(f"Persona {persona} names goal {goal}, which the corpus lacks")
            number = taken[goal] % COLLEAGUE_PHRASINGS + 1
            taken[goal] += 1
            if number not in by_goal[goal]:
                raise ValueError(f"{goal} has no phrasing {number}")
            task = _as(by_goal[goal][number], persona)
            tasks.append(task)
            caller_of[goal_unit(task)] = index
    return interleave(tasks, caller_of), caller_of


def newcomer_tasks(
    corpus: Corpus,
    plan: PersonaPlan,
) -> tuple[list[Task], dict[str, int]]:
    """Every goal once in its newcomer phrasing, for the caller after the personas.

    Returns:
        The tasks in corpus order and a map from task unit to the newcomer's
        caller index (the number of personas).

    Raises:
        ValueError: A goal has no newcomer phrasing.
    """
    by_goal = _phrasings(corpus)
    index = len(plan.personas)
    tasks: list[Task] = []
    for goal, phrasings in by_goal.items():
        if NEWCOMER_PHRASING not in phrasings:
            raise ValueError(f"{goal} has no phrasing {NEWCOMER_PHRASING} for the newcomer")
        tasks.append(_as(phrasings[NEWCOMER_PHRASING], NEWCOMER))
    return tasks, {goal_unit(task): index for task in tasks}


def users_per_goal(
    plan: PersonaPlan,
) -> dict[str, int]:
    """How many personas run each goal."""
    counts: dict[str, int] = defaultdict(int)
    for goals in plan.personas.values():
        for goal in goals:
            counts[goal] += 1
    return dict(counts)

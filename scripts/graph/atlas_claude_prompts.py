#!/usr/bin/env python3
"""Print the instructions a Claude subagent gets for one run of agent test 4.

Plan: "Agent test 4: Claude subagents on live keyless tools". The search setups get
agent test 3's search prompt word for word, and the handed setup its prompt; the rest
says how to use the command and the rules, and is the same for every run.

Usage:
    uv run python scripts/graph/atlas_claude_prompts.py --task TASK_ID --arm handed \\
        --run RUN_ID
"""

import argparse
import sys
from pathlib import Path

_SCRIPTS_DIR = Path(__file__).resolve().parent.parent
_REPO_ROOT = _SCRIPTS_DIR.parent
for _path in (str(_SCRIPTS_DIR), str(_REPO_ROOT)):
    if _path not in sys.path:
        sys.path.insert(0, _path)

from graph import atlas_agent as agent  # noqa: E402
from graph import atlas_live as live_mod  # noqa: E402

CLI: str = "python {cli} --run {run}"
SEARCH_COMMANDS: str = (
    f'    {CLI} search "what the tool should do"\n'
    f'    {CLI} call TOOL_ID \'{{{{"argument": "value"}}}}\'\n'
)
HANDED_COMMANDS: str = (
    f'    {CLI} tools\n    {CLI} call TOOL_NAME \'{{{{"argument": "value"}}}}\'\n'
)
ANSWER_COMMAND: str = f"    {CLI} answer <<'EOF'\n    your final answer\n    EOF\n"
SEARCH_MAPPING: str = (
    "In the text below, search_tools means the search command, call_tool means the call "
    "command, and replying with the final answer means submitting it with the answer command."
)
HANDED_MAPPING: str = (
    "The tools command lists the tools you are given; call one with the call command, "
    "giving its name and its arguments as a JSON object. Replying with the final answer "
    "means submitting it with the answer command."
)
TEMPLATE: str = """You are an assistant completing a user's request. You can reach tools only through one command, run with Bash:

{commands}
{mapping}

{setup}

Rules:
- Reach information only through that command. You may use standard command line tools, such as grep, head or a short script, to filter or work through the command's output when it is long. Do not otherwise read, list or search files on this machine, and do not search or browse the web. The tools reached through the command are your only source of information.
- You have at most 30 searches and tool calls in all.
- When you have everything, or once the command says the step limit is reached, submit your final answer for the user with the answer command. Then reply with only the word "done".

The user's request:
{task}
"""


def build_prompt(
    task_prompt: str,
    arm: str,
    run_id: str,
    cli_path: str,
) -> str:
    """Return one run's instructions."""
    if arm == "handed":
        commands, mapping, setup = HANDED_COMMANDS, HANDED_MAPPING, agent.SYSTEM_HANDED
    else:
        commands, mapping, setup = SEARCH_COMMANDS, SEARCH_MAPPING, live_mod.SYSTEM_SEARCH_V3
    commands = (commands + ANSWER_COMMAND).format(cli=cli_path, run=run_id)
    return TEMPLATE.format(commands=commands, mapping=mapping, setup=setup, task=task_prompt)


def main() -> int:
    """Print the instructions for one task, setup and run id."""
    parser = argparse.ArgumentParser(description="Print a subagent's instructions")
    parser.add_argument("--task", required=True)
    parser.add_argument("--arm", choices=agent.ARMS, required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--cli", required=True, help="Path to the command, as the agent runs it")
    args = parser.parse_args()
    task = next(task for task in agent._load_tasks(0) if task["id"] == args.task)
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    print(build_prompt(task["prompt"], args.arm, args.run, args.cli))
    return 0


if __name__ == "__main__":
    sys.exit(main())

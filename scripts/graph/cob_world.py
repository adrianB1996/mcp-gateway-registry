#!/usr/bin/env python3
"""Run Continual Orchestration Bench worlds inside its container, one JSON line per request.

``cob_service.py`` starts this in Docker without a network and talks to it over stdin and
stdout. It uses the benchmark's own runtime, tool descriptions and scoring. Its replies hold
benchmark data, which must not be committed.
"""

import json
import re
import sys
from typing import Any

# Imported for their side effect: they register checks that some tasks use.
import continual_orchestration_bench.derived_shock_continual  # noqa: F401
import continual_orchestration_bench.native_expansion  # noqa: F401
from continual_orchestration_bench.automationbench_runtime import AutomationBenchRuntime
from continual_orchestration_bench.bedrock_agent import (
    bedrock_tool_specs,
    tool_catalog_metadata,
)

DATA_FILE: str = "/bench/data/compiled/canonical-128.json"
COUNT_CHECKS: frozenset[str] = frozenset(
    {"slack_message_exists", "slack_message_in_channel", "slack_message_has_labeled_count"}
)


def _wanted_texts(
    check: dict[str, Any],
) -> list[str]:
    """The ``label: number`` texts a count check accepts; empty if it checks something else."""
    params = check["params"]
    if check["type"] == "slack_message_has_labeled_count":
        labels = params.get("aliases") or [params["label"]]
        return [f"{label}: {params['count']}" for label in labels]
    text = params.get("text_contains")
    return [text] if isinstance(text, str) and re.search(r":\s*\d+$", text) else []


def _plain(
    text: str,
) -> str:
    """Drop brackets and bold marks, the only differences the second score allows."""
    text = re.sub(r"\([^)]*\)", "", text.replace("*", ""))
    return re.sub(r"\s*:\s*", ":", re.sub(r"\s+", " ", text)).lower()


def passes_with_loose_counts(
    checks: list[dict[str, Any]],
    sent: list[str],
) -> bool:
    """The plan's second score: failed count checks pass if only brackets or bold differ."""
    for check in checks:
        if check["passed"]:
            continue
        wanted = _wanted_texts(check) if check["type"] in COUNT_CHECKS else []
        patterns = [re.escape(_plain(text)) + r"(?!\d)" for text in wanted]
        if not any(re.search(pattern, _plain(text)) for pattern in patterns for text in sent):
            return False
    return True


def _score(
    runtime: AutomationBenchRuntime,
) -> dict[str, Any]:
    score = runtime.score()
    checks = [
        {"type": item["type"], "passed": bool(item["passed"]), "params": item["params"]}
        for item in runtime.assertion_results
    ]
    sent = [
        str(call.arguments.get("text", ""))
        for call in runtime.calls
        if call.tool_name.startswith("slack_send") and not call.is_error
    ]
    return {
        "passed": score.strict_success,
        "passed_loose": score.strict_success or passes_with_loose_counts(checks, sent),
        "checks": len(checks),
        "failures": [check for check in checks if not check["passed"]],
    }


def _handle(
    request: dict[str, Any],
    data: dict[str, Any],
    worlds: dict[str, AutomationBenchRuntime],
) -> Any:
    services = tuple(data["tool_catalog"]["exposed_mcps"])
    if request["op"] == "catalog":
        if tool_catalog_metadata(services)["sha256"] != data["tool_catalog"]["sha256"]:
            raise ValueError("The tool list differs from the benchmark's own")
        specs = [spec["toolSpec"] for spec in bedrock_tool_specs(services)]
        return {"services": services, "tools": specs}
    if request["op"] == "open":
        family, _, index = request["task"].rpartition(":")
        for item in data["episodes"]:
            episode = item["episode"]
            if (episode["family_id"], episode["episode_index"]) == (family, int(index)):
                world = AutomationBenchRuntime(item["task"], exposed_mcps=services)
                worlds[request["run"]] = world
                return {"prompt": item["task"]["prompt"], "version": episode["policy_version"]}
        raise ValueError(f"Unknown task {request['task']}")
    if request["op"] == "call":
        done = worlds[request["run"]].execute(request["tool"], request["arguments"])
        return {"output": done.output, "is_error": done.is_error}
    if request["op"] == "close":
        return _score(worlds.pop(request["run"]))
    raise ValueError(f"Unknown operation {request['op']}")


def main() -> None:
    """Answer requests until stdin closes."""
    replies, sys.stdout = sys.stdout, sys.stderr  # so nothing the benchmark prints mixes in
    with open(DATA_FILE, encoding="utf-8") as handle:
        data = json.load(handle)
    worlds: dict[str, AutomationBenchRuntime] = {}
    for line in sys.stdin:
        try:
            reply = {"result": _handle(json.loads(line), data, worlds)}
        except Exception as error:  # noqa: BLE001 - one bad request must not end every run
            reply = {"failed": f"{type(error).__name__}: {error}"}
        replies.write(json.dumps(reply, default=str) + "\n")
        replies.flush()


if __name__ == "__main__":
    main()

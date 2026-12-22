"""Stage 1 check of EnterpriseOps-Gym: tools, resets and pass/fail checks, with no model."""

import asyncio
import collections
import json
import logging
import sys
import time
import types

sys.path.insert(0, "/bench/src")
for name in ("langchain_core", "langchain_core.messages", "benchmark.llm_client"):
    sys.modules[name] = types.ModuleType(name)
sys.modules["langchain_core.messages"].HumanMessage = sys.modules[
    "langchain_core.messages"
].SystemMessage = object
sys.modules["benchmark.llm_client"].LLMClient = object
sys.modules["benchmark.llm_client"].get_text_content = str
from benchmark.mcp_client import MCPClient, create_database_from_file, delete_database
from benchmark.models import VerifierConfig
from benchmark.verifier import VerifierEngine

logging.disable(logging.CRITICAL)
tasks = json.load(open("/bench/tasks/tasks.json"))


async def check_all(task, url, db):
    server = task["gym_servers_config"][0]
    client = MCPClient(
        base_url=url, mcp_endpoint="/mcp", database_id=db, context=server.get("context") or {}
    )
    engine = VerifierEngine({server["mcp_server_name"]: client}, None)
    return [
        await engine.execute_verifier(
            VerifierConfig(**v), {}, db, server.get("context"), server["mcp_server_name"]
        )
        for v in task["verifiers"]
    ]


async def main():
    seeds, tools = {}, {}
    out = collections.defaultdict(collections.Counter)
    seed_times, untouched_pass, errors, missing_tool = (
        [],
        [],
        collections.Counter(),
        collections.Counter(),
    )
    for t in tasks:
        d, s = t["domain"], t["gym_servers_config"][0]
        url = f"http://{d}:8005"
        if s["seed_database_file"] not in seeds:
            a = time.time()
            seeds[s["seed_database_file"]] = (
                url,
                create_database_from_file(url, "/bench/dbs/" + s["seed_database_file"]),
            )
            seed_times.append(time.time() - a)
        db = seeds[s["seed_database_file"]][1]
        if d not in tools:
            c = MCPClient(
                base_url=url, mcp_endpoint="/mcp", database_id=db, context=s.get("context") or {}
            )
            await c.connect()
            tools[d] = {x["name"]: x for x in await c.list_tools()}
        for name in t["selected_tools"]:
            if name not in tools[d]:
                missing_tool[(d, name)] += 1
        res = await check_all(t, url, db)
        out[d]["tasks"] += 1
        out[d]["checks"] += len(res)
        out[d]["checks true on untouched data"] += sum(bool(r["passed"]) for r in res)
        for r in res:
            if r.get("error"):
                errors[(d, r["error"][:110])] += 1
        if all(r["passed"] for r in res):
            untouched_pass.append((d, t["task_id"]))
    for d in out:
        print(d, dict(out[d]), "tools", len(tools[d]))
    print(
        "seed files",
        len(seeds),
        "seconds each: max %.1f mean %.1f" % (max(seed_times), sum(seed_times) / len(seed_times)),
    )
    print(
        "tasks passing with nothing done",
        collections.Counter(d for d, _ in untouched_pass),
        untouched_pass[:5],
    )
    print("check errors", errors.most_common(8))
    print("needed tools the server lacks", missing_tool.most_common(12))
    json.dump({d: list(v.values()) for d, v in tools.items()}, open("/out/tools.json", "w"))
    json.dump(untouched_pass, open("/out/untouched_pass.json", "w"))
    for url, db in seeds.values():
        delete_database(url, db)


asyncio.run(main())

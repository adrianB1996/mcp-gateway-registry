"""Run one flow task with the gateway client and print every message, to see why answers come back empty."""
import asyncio, json, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from brain_eval import run_baseline as rb
from brain_eval import run_tasks as rt
from brain_eval.auth import TokenSource, load_client_credentials

S = Path(sys.argv[1]); text = sys.argv[2]
corpus = Path("tests/fixtures/brain_eval/corpus-flows.json")
fake = rb._start_fake_servers(S / "debug_calls.jsonl", "host.docker.internal:9100", S / "debug_fake.log", corpus, False)

async def main():
    source = TokenSource(load_client_credentials(Path(".oauth-tokens/admin-bot.json")))
    token = source.token(min_seconds=60)
    eval_agent, model = rt._configure_agent("ollama", "gemma4:12b", "http://localhost", token, 32768, 512)
    tools, instructions = await rt.load_gateway(eval_agent, "http://localhost", token)
    graph = eval_agent.create_react_agent(model, [*tools, eval_agent.invoke_mcp_tool])
    prompt = rt.client_prompt(instructions).format(current_utc_time=eval_agent.current_utc_time)
    eval_agent.agent_settings.auth_token = token
    state = await graph.ainvoke({"messages": [{"role": "system", "content": prompt}, {"role": "user", "content": text}]}, config={"recursion_limit": 60})
    for m in state["messages"][1:]:
        kind = m.type
        if kind == "ai":
            print(f"AI content={m.content!r:.300} tool_calls={[ (c['name'], json.dumps(c['args'])[:160]) for c in m.tool_calls]} meta={ {k: m.response_metadata.get(k) for k in ('done_reason','eval_count')} }")
        else:
            print(f"{kind.upper()} {getattr(m,'name','')}: {str(m.content)[:160]!r}")
try:
    asyncio.run(main())
finally:
    fake.terminate(); fake.wait(timeout=10)

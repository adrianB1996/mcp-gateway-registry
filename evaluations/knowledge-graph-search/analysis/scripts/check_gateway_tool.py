"""Print whether the gateway's search_registry tool takes use_case (current tool) or not (upstream's)."""
import asyncio, sys
from pathlib import Path
sys.path.insert(0, "scripts")
from brain_eval.auth import TokenSource, load_client_credentials
from brain_eval.gateway_client import load_gateway
from brain_eval.run_tasks import load_eval_agent

token = TokenSource(load_client_credentials(Path(".oauth-tokens/eval-caller-1.json"))).token(60)
tools, _ = asyncio.run(load_gateway(load_eval_agent(), "http://localhost", token))
search = next(t for t in tools if t.name == "search_registry")
schema = search.args_schema if isinstance(search.args_schema, dict) else search.args_schema.model_json_schema()
print("search_registry use_case:", "use_case" in str(schema.get("properties", {})), "| description mentions use_case:", "use_case" in (search.description or ""))

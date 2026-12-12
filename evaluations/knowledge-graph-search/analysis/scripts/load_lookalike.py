"""Register only the look-alike corpus's padding servers, with its fake servers up so each passes the scan."""
import argparse, json, sys, time
from pathlib import Path
sys.path.insert(0, "scripts")
from brain_eval import run_baseline as rb
from brain_eval import run_retrieval as rr
from brain_eval.corpus import Corpus
from brain_eval.harness import load_servers
from api.registry_client import InternalServiceRegistration

S = Path(sys.argv[1]); corpus_path = Path(sys.argv[2])
fake = rb._start_fake_servers(S / "lookalike_calls.jsonl", "host.docker.internal:9100", S / "lookalike_fake.log", corpus_path, True)
try:
    time.sleep(10)
    corpus = Corpus.model_validate(json.loads(corpus_path.read_text(encoding="utf-8")))
    servers = [s for s in corpus.servers if s.padding]
    print("registering", len(servers), "padding servers", flush=True)
    client = rr._client(argparse.Namespace(registry_url="http://localhost", client_credentials=Path(".oauth-tokens/admin-bot.json"), token_file=None))
    started = time.time()
    count = load_servers(client, servers, "http://host.docker.internal:9100", InternalServiceRegistration)
    print(f"registered {count} in {time.time() - started:.0f}s", flush=True)
    time.sleep(30)
    disabled = [s.name for s in servers if not client.get_server(f"/{s.name}").is_enabled]
    print("disabled after scan:", len(disabled), disabled[:10], flush=True)
finally:
    fake.terminate(); fake.wait(timeout=10)

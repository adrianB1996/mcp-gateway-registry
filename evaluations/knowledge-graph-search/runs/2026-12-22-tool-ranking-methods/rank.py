"""Offline tool ranking by method. Input: servers and queries. Output: ranked tool keys per query."""
import json, math, re, sys
from collections import Counter
sys.path.insert(0, "/app")
import numpy as np
from sentence_transformers import SentenceTransformer
import registry.repositories.documentdb.search_repository as sr
from registry.repositories.documentdb.tool_search import build_tool_documents, tool_keyword_score
model = SentenceTransformer("/app/registry/models/all-MiniLM-L6-v2")
def emb(t):
    v = np.asarray(model.encode(t, show_progress_bar=False)); return v / np.linalg.norm(v, axis=1, keepdims=True)
def terms(t): return [w for w in re.split(r"[\W_]+", t.lower()) if len(w) > 2 and w not in sr._STOPWORDS]
D = json.load(open("/data/in.json")); OUT = {}
for name, d in D.items():
    docs = [x for s in d["servers"] for x in build_tool_documents(s["path"], s["info"], s["info"]["tool_list"], True)]
    keys = [f"{x['server_path'].strip('/')}/{x['tool_name']}" for x in docs]; n = len(docs)
    M = emb([x["text_for_embedding"] for x in docs]); Q = emb([q for q, _ in d["queries"]])
    tf = [Counter(terms(x["text_for_embedding"])) for x in docs]; dl = np.array([sum(c.values()) for c in tf]); avg = dl.mean()
    df = Counter(w for c in tf for w in c)
    post = {}
    for i, c in enumerate(tf):
        for w, f in c.items(): post.setdefault(w, []).append((i, f))
    def bm25(q):
        s = np.zeros(n)
        for w in set(terms(q)):
            idf = math.log(1 + (n - df[w] + .5) / (df[w] + .5))
            for i, f in post.get(w, ()): s[i] += idf * f * 2.2 / (f + 1.2 * (.25 + .75 * dl[i] / avg))
        return s
    out = {m: [] for m in ("vector", "hybrid", "bm25_hybrid", "keyword_only", "bm25_only")}
    for (q, lim), v in zip(d["queries"], Q):
        cos = M @ v; toks, _ = sr._apply_exact_terms(q, sr._tokenize_query(q))
        kw = np.array([tool_keyword_score(x, toks) for x in docs]); bm = bm25(q)
        vr = np.empty(n); vr[np.argsort(-cos, kind="stable")] = np.arange(1, n + 1); base = 1 / (60 + vr)
        def order(s): return np.lexsort((-cos, -s))[: int((s > 0).sum())]
        def fuse(s): o = order(s); f = base.copy(); f[o] += 1 / (60 + np.arange(1, len(o) + 1)); return np.argsort(-f, kind="stable")
        for m, o in (("vector", np.argsort(-cos, kind="stable")), ("hybrid", fuse(kw)), ("bm25_hybrid", fuse(bm)), ("keyword_only", order(kw)), ("bm25_only", order(bm))):
            out[m].append([keys[i] for i in o[:lim]])
    OUT[name] = out; print(name, n, "tools", len(d["queries"]), "queries", flush=True)
json.dump(OUT, open("/data/out.json", "w"))

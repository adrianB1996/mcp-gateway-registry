# Retrieval baseline, arm A, core corpus

Today's search (arm A) on the frozen corpus: 22 servers, 167 tools, 22 skills. This is the number Phase 1's improved search has to beat.

## Setup

| | |
|---|---|
| Date | 2026-11-28 |
| Images | Prebuilt upstream `latest`, built 2026-11-24, pulled 2026-11-28: registry `sha256:00163b31bab9`, auth-server `sha256:2fc42049b46a`, mcpgw `sha256:84a3dc43f121` (recorded afterwards from the running stack, which was not re-pulled between runs) |
| Code | `feat/brain-eval-task-runner` at `0e386a25`, with the harness change that searches servers and tools together (committed in `0e386a25`) |
| Registry | Prebuilt `latest` images on a local Docker Compose stack, `sentence-transformers` embeddings (`all-MiniLM-L6-v2`) on the CPU |
| Corpus | `tests/fixtures/brain_eval/corpus.json`, SHA-256 `558f349fc283...`, matches `manifest.json` |
| Skills | Loaded from the fork's `main` on GitHub |
| Machine | Windows 11, Docker Desktop, Intel i5-14400F, 32 GB RAM |
| Overrides | The local-only SSRF overrides in `scripts/brain_eval/README.md` |

```bash
uv run python scripts/brain_eval/run_retrieval.py --arm A \
    --skill-base-url https://github.com/adrianB1996/mcp-gateway-registry/blob/main/tests/fixtures/brain_eval/skills \
    --output baseline-core.json
# then, after the harness fix, search again without re-registering:
uv run python scripts/brain_eval/run_retrieval.py --arm A --skip-load --output baseline-core.json
```

## Results

| Lookups | Queries | Top-1 | NDCG@10 | Recall@10 | MRR |
|---|---|---|---|---|---|
| Server purpose | 33 | 0.85 | 0.90 | 0.94 | 0.89 |
| Skill | 33 | 0.94 | 0.98 | 1.00 | 0.97 |
| Tool name | 97 | 0.94 | 0.95 | 0.95 | 0.94 |
| Tool capability | 33 | 0.33 | 0.68 | 0.92 | 0.61 |

Collision ladder: 0.5 top-1 at levels 1, 5 and 10 (40 cases each).

## Findings

- Tool capability is the weak category: the right tool is found 92% of the time but ranks first a third of the time.
- In 19 of 40 collision cases the right server's copy of the generic tool is not in the results at all, so the ladder misses come from tools never reaching the list, not from bad ordering.
- The first run scored every tool lookup as zero because the harness asked search for `tool` alone, which returns nothing in this registry. The report here is from the corrected run.

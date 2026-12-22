# PR 1 on the newest upstream main, and embedding models

*Fixed 2026-12-22, before any run.*

## What is tested

1. **Tool-level search on the newest upstream `main`.** PR 1 (`feat(search): index each MCP tool as its own search document`) rebased onto upstream `main` at `c263fc51` (26 commits after finding 71's base `1c350957`; none touch search). Same tests as finding 71: our corpus and MCP-Atlas, with `SEARCH_TOOL_DOCUMENTS_ENABLED` off (upstream's search) and on, each on a fresh database.
2. **Embedding models.** The registry's search works with any embedding model it supports. The tests so far used the default `all-MiniLM-L6-v2`. Exploration in the graph experiment (kg-search findings 8 and 9) suggested a larger model finds servers and look-alike tools better. This test measures it for tool-level search itself.

## Models

All keyless and local. MiniLM runs inside the registry (`sentence-transformers`); the others run in Ollama and are reached through the registry's OpenAI-compatible provider (`EMBEDDINGS_PROVIDER=litellm`, `EMBEDDINGS_MODEL_NAME=openai/<model>`, `EMBEDDINGS_API_BASE=http://host.docker.internal:11434/v1`).

| Model | Dimensions | Where it runs |
|---|---|---|
| `all-MiniLM-L6-v2` (default) | 384 | Registry, CPU |
| `nomic-embed-text` | 768 | Ollama |
| `mxbai-embed-large` | 1024 | Ollama |
| `qwen3-embedding:0.6b` | 1024 | Ollama |

## Runs

- **Our corpus** (`tests/fixtures/brain_eval/corpus.json`, 187 tools, 219 lookups plus the collision ladder): for each model, tool documents off and on, each on a fresh database. 8 runs.
- **MCP-Atlas** (526 real servers, 5,019 tools, the 250 test tasks): MiniLM off and on (the repeat of finding 71), then tool documents on for each of the three Ollama models. 5 runs.

## Measures and decision

- **Primary, PR 1 on new main**: with MiniLM, tool documents on against off. Our corpus: right tool first (top-1), paired over the 219 lookups. MCP-Atlas: needed tools in the top 10, step by step, paired over the 250 tasks. PR 1 holds if both corpora gain with bootstrap interval and sign-flip test agreeing, as in finding 71.
- **Secondary, tool documents with each model**: on against off for each model, same measures.
- **Secondary, models compared**: each Ollama model with tool documents on against MiniLM with tool documents on, paired, same measures plus NDCG@10, per lookup category and collision ladder top-1 at 10 copies. Six comparisons (three models, two corpora); Holm correction across them.
- **Also recorded**: time to load and index each corpus, and search time per lookup, because a larger model costs indexing time and needs a GPU or a hosted endpoint.

What the result decides: the PR keeps MiniLM as the default either way (it ships in the image and needs no service). A model that clearly beats MiniLM on both corpora is named in the PR and the docs as a recommended option; otherwise the PR only says other models work and gives the numbers.

## Limits fixed in advance

- One run per setting; the corpora are fixed, so reruns would give the same ranking unless the model is non-deterministic.
- Ollama models run on the local GPU; their timings do not transfer to a hosted endpoint.
- Server, agent and skill results also change with the model; only tool ranking is measured here.

## Added before any ToolRet run: ToolRet (2026-12-22)

[ToolRet](https://arxiv.org/abs/2503.01763) (Hugging Face `mangopy/ToolRet-Tools` and `mangopy/ToolRet-Queries`) is a public tool-retrieval benchmark: 44,453 tools and 7,961 queries from 35 earlier datasets, each query with its correct tools. Its sources keep their own licenses, so the data stays out of the repository.

ToolRet tools have no servers, so it cannot test one vector per server against one per tool. It tests what PR 1 adds: ranking each tool by its own search document, over a large corpus, with each embedding model.

- **Method**: each tool becomes a PR 1 tool document with the registry's own code, inside the PR 1 image: `tool_embedding_text` (name, description, parameter names; no server context, since ToolRet has none), embedded with the registry's embedding client for each of the four models, then ranked over the whole corpus by `_rank_tool_documents` (vector and keyword scores fused, the registry's default). Queries are sent without ToolRet's instructions, as an agent's search reaches the registry.
- **Measures**: ToolRet's own, NDCG@10 and completeness@10 (all correct tools in the top 10), averaged within its three groups (web, code, customized) and then across them, as the paper reports. Also recall@10.
- **Check against the paper**: the same pipeline with the vector score alone and MiniLM should land near the paper's MiniLM figure without instructions (NDCG@10 16.30). A large gap means the pipeline differs from theirs and is reported as such.
- **Comparisons**: each Ollama model against MiniLM, both fused, paired over the queries (bootstrap and sign-flip on NDCG@10, Holm across the three). Fused against vector alone for MiniLM, to show what the keyword part adds.
- **Mapping fixed now**: name from `name` (else `api_call`); description from `description` (else `func_description`, else `description_for_human`); parameter names from `parameters.properties`, else the keys of `parameters`, else the `name` of each entry in `required_parameters` and `optional_parameters`. A tool with no description gets the start of its documentation text (up to 500 characters).

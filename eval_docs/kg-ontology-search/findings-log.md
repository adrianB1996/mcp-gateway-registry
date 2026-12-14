# Ontology graph search: findings log

Findings from the experiment in [plan.md](plan.md), in the order they came in. Numbering starts at 1; the brain eval's findings 1 to 67 live on `feat/brain-phase2-personal-memory`.

## 1. The local builder can think itself out of an answer (2026-12-14)

With Ollama's default, `gemma4:12b` reasons before it answers. On the core corpus that worked for 27 of 28 servers, all on the first try, but for one server (`/dealflow`, 8 tools) it spent the whole token budget reasoning (12,546 characters, `done_reason: length`) and returned an empty reply, three times, since temperature 0 makes each retry the same. The builder now sends `think: false` (prompt version 2), logs any reply cut at the token limit, and the cache keys on the prompt version, so no reply from the old setting is reused.

## 2. Embedding merges join opposite verbs (2026-12-14)

Merging action labels by `nomic-embed-text` similarity at 0.92 joined "request code reviews" with "provide code reviews" and "tick off close checklist" with "get close checklist": in short phrases the shared object outweighs the verb. The genuine merges in the same run all kept their verb ("open an incident" and "open incident", "merge pull requests" and "merge pull request"). Actions now merge only when their first word matches; other close pairs are reported for review, not merged. Entities and capabilities have no verb and keep the plain threshold.

## 3. MCP-Atlas tool descriptions have to be recovered (2026-12-14)

MCP-Atlas lists its 220 tools by name only; its server template pins packages and holds no descriptions either. verified-mcp-tools describes 5 of them by server and name; Glama's catalog needs a key and attribution. `scripts/graph/atlas_tool_sources.py` downloads each pinned package as an archive, never runs it, and reads each description next to the tool's name: 166 of 220 found. Of the 54 missing, 25 are on four servers the template does not list (AniList, F1, Rijksmuseum, balldontlie) and 11 are Notion's, generated from an OpenAPI file at run time. Missing tools enter the registry with an empty description, the same text for every search setup.

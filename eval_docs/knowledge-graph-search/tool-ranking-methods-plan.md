# Tool ranking: vector only, today's hybrid, and BM25

*Fixed 2026-12-22, before any score was read.*

**Question**: does the keyword half of tool-level search help, and would BM25 do better than the simple keyword score PR 1 uses?

**Setup**: an offline replay with PR 1's own document builder, keyword score and rank fusion (reciprocal rank fusion, k = 60), and the default embedding model. Every method ranks the same tools for the same queries. Six tools are returned per search, as the registry does.

**Methods**
1. Vector only.
2. Today's hybrid: vector plus the simple keyword score (name 3, description 2, server 1.5, tag 1, for any matching word).
3. BM25 hybrid: vector plus BM25, fused the same way. Standard settings (k1 = 1.2, b = 0.75), not tuned. BM25 reads the text that is embedded, split on punctuation and underscores, with the registry's stopwords.
4. Each keyword score alone, for reference only.

**Measures**: our corpus, right tool first (219 lookups) and right copy among 10 (40 cases). MCP-Atlas, needed tools in the top 10, step by step and with the full message (250 tasks).

**Comparisons**: 2 against 1, 3 against 2, and 3 against 1, on all four measures. A difference is clear when the paired bootstrap interval and the sign-flip test agree, with Holm correction over the 12 tests.

**Decision**
- Keep the keyword half if vector only is clearly worse on any measure.
- Propose BM25 if its hybrid is clearly better than today's on at least one measure and clearly worse on none. It would be a follow-up to PR 1, linked to upstream #1770, unless the change is very small.

**Check first**: method 2 must reproduce the live runs (0.863, 0.925, 0.126, 0.095) to within 0.02, or the replay is not trusted.

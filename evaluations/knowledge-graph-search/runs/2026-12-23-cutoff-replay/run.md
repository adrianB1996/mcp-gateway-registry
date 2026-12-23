# 2026-12-23-cutoff-replay

## What and why

Personal memory counts every past search whose use case scores at least 0.3 against the new one. A close match can then be crowded out by many weak ones. On ToolRet, a cut-off that follows the best match found every needed tool on 81% of repeated jobs, against 41% (finding 45 in the ontology graph log on `feat/kg-ontology-search`). This replay checks that rule on our own corpus before it goes into the code.

It replays the three brain-off runs in which the agents wrote a `use_case` on every search. For each run and caller, memory holds the searches of rounds 1 and 2, each with every tool its task called. Round 3 looks memory up. The registry's own scoring and recall functions are used.

| Rule | A past search counts when it scores |
|---|---|
| Old | at least 0.3 |
| New, lowest 0.2 | at least 70% of the closest one, and at least 0.2 |
| New, lowest 0.3 | at least 70% of the closest one, and at least 0.3 |

**Rule for the decision, written before scoring**: the new cut-off goes in unless it clearly recalls fewer expected tools on repeated goals, or clearly adds more wrong tools on held-out goals. "New, lowest 0.2" was the version planned. "New, lowest 0.3" was added after that one failed.

## Setup

| | |
|---|---|
| Date | 2026-12-23 |
| Runs replayed | [lc-uc-arm-b-1](../2026-12-06-lc-uc-arm-b-1/run.md), [-2](../2026-12-06-lc-uc-arm-b-2/run.md), [-3](../2026-12-06-lc-uc-arm-b-3/run.md) |
| Embeddings | `all-MiniLM-L6-v2`, as the registry uses |
| Files | `result.json` |

```bash
R=evaluations/knowledge-graph-search/runs
uv run python scripts/brain_eval/cutoff_replay.py $R/2026-12-06-lc-uc-arm-b-{1,2,3}/tasks.json \
    --model <all-MiniLM-L6-v2 folder> --output $R/2026-12-23-cutoff-replay/result.json
```

## Results

Round 3, per task:

| Rule | Repeated goals (183): expected tools recalled | Wrong tools | Held-out goals (63): expected tools recalled | Wrong tools |
|---|---|---|---|---|
| Old | 68.1% | 0.88 | 0.0% | 0.38 |
| New, lowest 0.2 | 80.1% | 1.57 | 6.3% | 2.41 |
| New, lowest 0.3 | 67.3% | 0.72 | 0.0% | 0.38 |

Change from the old rule, with 95% paired bootstrap intervals:

| Rule | Repeated: recalled | Repeated: wrong tools | Held-out: wrong tools |
|---|---|---|---|
| New, lowest 0.2 | +0.119 (+0.073 to +0.170) | +0.69 (+0.47 to +0.93) | +2.03 (+1.57 to +2.51) |
| New, lowest 0.3 | -0.008 (-0.019 to 0.000) | -0.16 (-0.23 to -0.09) | 0.00 (0.00 to 0.00) |

The verdict is in [finding 74](../../../../eval_docs/knowledge-graph-search/findings-log.md#74-a-memory-cut-off-that-follows-the-best-match-drops-wrong-tools-as-long-as-the-lowest-score-stays-at-03).

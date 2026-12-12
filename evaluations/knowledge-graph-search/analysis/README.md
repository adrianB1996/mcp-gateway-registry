# Analysis behind findings 65 to 67

The scripts, outputs and inputs behind findings 65 to 67 in [findings-log.md](../../../eval_docs/knowledge-graph-search/findings-log.md) and the Claude API cost estimate in [branch-split-plan.md](../../../eval_docs/knowledge-graph-search/branch-split-plan.md), plus three scripts that earlier findings cite as evidence. They began as scratch work outside the repository and are kept here so the branch holds what the findings rest on. Their statistics are meant to move into `scripts/brain_eval/compare_runs.py` with the eval pull request.

## Contents

Analysis scripts, in `scripts/`:
- `selection.py`: needed tools, look-alike copies and writes at 5,000 tools.
- `history.py`: rescores every experiment with `compare_runs`. `pooled.py` pools those comparisons (fixed effect).
- `fairness_audit.py`, `fairness_audit_lib.py` and `fairness_history.py`: finding 67, covering false alarms on replicate runs, sign-flip p, Holm correction, precision, schedule and random effects.
- `scale_stats.py`: call counts per setup for the base and 5,000-tool runs: look-alike calls, unrequested writes and skill reads.
- `check_gateway_tool.py`: prints whether the gateway's `search_registry` takes `use_case` (this branch's tool) or not (upstream's).
- `token_use.py` and `token_cost.py`: token totals over every run, and the cost estimate.
- `debug_flow_task.py`, `second_hop_flows.py` and `dataflow_replay.py`: evidence scripts that earlier findings cite.

Run scripts, also in `scripts/`:
- the `.sh` batches behind the memory, skill-link, learning-curve and 5,000-tool runs, kept as the record of how those runs were made;
- `load_lookalike.py`, which registered the padding servers for the 5,000-tool runs, and `check_flagged_search.py`, which checked search after two servers were re-enabled;
- `file_scale.py`, `file_server_level.py` and `file_final.py`, which wrote the run pages for the 5,000-tool batches.

Also:
- `outputs/`: what the analysis scripts printed when the findings were written.
- `corpora/corpus-flows-enterprise-lookalike-5000.json`: the long-flow corpus padded to 5,014 tools, SHA-256 `64e12b1f1b30...`.
- `mcpgw-upstream-tool/`: the gateway image with upstream's original `search_registry` tool, for the runs that used it. `server.py` is upstream's `servers/mcpgw/server.py` at this branch's merge base (`1a09d6d7`), byte for byte. Build it on top of the eval's gateway image: `docker build -t brain-eval-mcpgw-server:upstream-tool evaluations/knowledge-graph-search/analysis/mcpgw-upstream-tool`.

## The padded corpora

The enterprise corpus padded to 5,000 look-alike tools is not stored. `uv run python scripts/brain_eval/build_corpus.py --lookalike 5000 --padded-dir <folder>` rebuilds it with the SHA-256 its run pages record (`4ecececb3f44...`).

The long-flow corpus at 5,000 tools is `tests/fixtures/brain_eval/corpus-flows.json` plus every server of that enterprise corpus it lacks, each marked as padding: 614 servers added, 5,014 tools in all. It was written with `json.dumps(data, indent=2)` and a final newline rather than in the corpus writer's format. Rebuilt that way on 2026-12-12 it matched this file byte for byte. The file is kept so its hash can be checked without a rebuild.

## Rerunning

The scripts ran from one scratch folder that held them and their outputs. To rerun one, copy `scripts/` to a folder of your own and run it from the worktree root, for example `uv run python <folder>/history.py <folder>`. The argument is that folder for `history.py`, `pooled.py`, `fairness_audit.py`, `fairness_history.py` and `token_use.py`, and the padded enterprise corpus file for `selection.py` and `scale_stats.py`. All of them read the run records in `evaluations/knowledge-graph-search/runs/`.

Checked that way on 2026-12-12, `history.py`, `pooled.py`, `token_use.py`, `selection.py` and `fairness_audit.py` reproduced their saved outputs exactly. `token_cost.py` reproduced its figures. The saved `token_cost.txt` also begins with a summary that `token_use.py` printed when imported, before it had a `main()` function.

The batch scripts restart the local registry, swap the gateway image and start the fake servers, so they need the local stack from [local-setup-notes.md](../../../eval_docs/knowledge-graph-search/local-setup-notes.md). They read two settings:
- `REPO`: the worktree root. It defaults to the repository you run them from.
- `EVAL_SCRATCH`: a folder for their logs. It must also hold copies of these scripts, since a batch loads functions from the others there. The padded corpora go in its `brain-eval-lookalike/` folder.

Two of them first waited for an earlier batch through a file in the session that ran them; in these copies a comment replaces that wait. The batches have not been rerun from this folder.

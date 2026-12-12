#!/bin/bash
# Final evidence batch, on a registry padded to 5,000 look-alike tools:
#  1. memory on long cross-server workflows: tool-level search with memory off (B) and on (C), 3 runs each;
#  2. the original search_registry tool (no use_case) with tool-level search on the enterprise pack, 3 runs,
#     to pair with scale-5000-arm-b (current tool, tool-level search).
# Starts when the upstream-tool batch has ended; always restores the current gateway image and leaves
# tool documents on, brain on, skill links off, padding removed.
set -u
export MSYS_NO_PATHCONV=1
REPO="${REPO:-$(git rev-parse --show-toplevel)}"
S="${EVAL_SCRATCH:?set EVAL_SCRATCH, see ../README.md}"
SW="$(cygpath -w "$S")"
cd "$REPO" || exit 1
# The original batch waited here for the previous one to end; start it only when no other run is going.
PY=.venv/Scripts/python.exe
RUNS=evaluations/knowledge-graph-search/runs
DAY="$(date +%F)"
ENTPAD="$SW\\brain-eval-lookalike\\corpus-enterprise-lookalike-5000.json"
FLOWPAD="$SW\\brain-eval-lookalike\\corpus-flows-enterprise-lookalike-5000.json"
eval "$(sed -n '/^restart_registry()/,/^}/p' "$S/arm_c_more.sh")"
eval "$(sed -n '/^eval_processes()/,/^}/p;/^wait_idle()/,/^}/p;/^run()/,/^}/p' "$S/lc_runs.sh")"
eval "$(sed -n '/^setup_env()/,/^}/p' "$S/plain_batch.sh")"
eval "$(sed -n '/^use_gateway()/,/^}/p' "$S/upstream_tool_batch.sh")"
finish() {
    wait_idle "final reset"
    use_gateway current-tool True
    $PY scripts/brain_eval/run_retrieval.py --remove-padding --corpus "$ENTPAD" --client-credentials .oauth-tokens/admin-bot.json > "$S/final_remove.log" 2>&1
    tail -1 "$S/final_remove.log"
    setup_env true true
    echo "reset: current gateway tool, tool documents on, brain on, links off, padding removed"
}
trap finish EXIT
TASKS="--rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date $DAY --max-steps 60"

wait_idle "loading padding"
$PY "$SW\\load_lookalike.py" "$SW" "$ENTPAD" > "$S/final_load.log" 2>&1 || { echo "padding load FAILED"; exit 1; }
grep "disabled after scan" "$S/final_load.log" | cut -c1-40
for n in 1 2 3; do
    setup_env false true; COMMON="$TASKS --corpus $FLOWPAD" run "flows-5000-arm-b-$n" "$S/flows_5000_b_$n.log" --arm B
    setup_env true true;  COMMON="$TASKS --corpus $FLOWPAD" run "flows-5000-arm-c-$n" "$S/flows_5000_c_$n.log" --arm C --memory
done
setup_env false true
use_gateway upstream-tool False || exit 1
for n in 1 2 3; do
    COMMON="$TASKS --corpus $ENTPAD" run "scale-5000-upstream-tool-b-$n" "$S/up_b_5000_$n.log" --arm B-upstream-tool
done
echo "final batch done"

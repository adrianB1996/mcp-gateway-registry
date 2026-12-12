#!/bin/bash
# Memory at enterprise scale on long cross-server workflows: the long-flow tasks on a registry padded
# with 5,000 look-alike tools, tool-level search with memory off (B) and on (C), three runs each.
# Starts when the upstream-tool batch has ended; leaves the registry with tool documents on, brain on.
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
trap 'wait_idle "final reset"; setup_env true true; echo "reset: tool documents on, brain on, links off"' EXIT
COMMON="--rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date $DAY --corpus $FLOWPAD --max-steps 60"

wait_idle "loading padding"
$PY "$SW\\load_lookalike.py" "$SW" "$ENTPAD" > "$S/flows_load.log" 2>&1 || { echo "padding load FAILED"; exit 1; }
grep "disabled after scan" "$S/flows_load.log" | cut -c1-40
for n in 1 2 3; do
    setup_env false true; run "flows-5000-arm-b-$n" "$S/flows_5000_b_$n.log" --arm B
    setup_env true true;  run "flows-5000-arm-c-$n" "$S/flows_5000_c_$n.log" --arm C --memory
done
wait_idle "removing padding"
$PY scripts/brain_eval/run_retrieval.py --remove-padding --corpus "$ENTPAD" --client-credentials .oauth-tokens/admin-bot.json > "$S/flows_remove.log" 2>&1
tail -1 "$S/flows_remove.log"
echo "flows scale batch done"

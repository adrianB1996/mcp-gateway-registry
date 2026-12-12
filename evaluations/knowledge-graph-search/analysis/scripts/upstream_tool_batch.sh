#!/bin/bash
# Server-level search with upstream's search_registry tool (no use_case), at 5,000 look-alike tools:
# the registry as upstream ships it. The gateway image is swapped for these runs and always restored.
set -u
export MSYS_NO_PATHCONV=1
REPO="${REPO:-$(git rev-parse --show-toplevel)}"
S="${EVAL_SCRATCH:?set EVAL_SCRATCH, see ../README.md}"
SW="$(cygpath -w "$S")"
cd "$REPO" || exit 1
PY=.venv/Scripts/python.exe
RUNS=evaluations/knowledge-graph-search/runs
DAY="$(date +%F)"
PADDED="$SW\\brain-eval-lookalike\\corpus-enterprise-lookalike-5000.json"
eval "$(sed -n '/^restart_registry()/,/^}/p' "$S/arm_c_more.sh")"
eval "$(sed -n '/^eval_processes()/,/^}/p;/^wait_idle()/,/^}/p;/^run()/,/^}/p' "$S/lc_runs.sh")"
eval "$(sed -n '/^setup_env()/,/^}/p' "$S/plain_batch.sh")"
use_gateway() {  # use_gateway <upstream-tool|current-tool> <expected use_case True|False>
    docker tag "brain-eval-mcpgw-server:$1" brain-eval-mcpgw-server:latest
    docker compose -p brain-eval -f docker-compose.yml up -d --no-deps mcpgw-server 2>&1 | grep -v "not set\|obsolete"
    for _ in $(seq 1 40); do
        out="$($PY "$SW\\check_gateway_tool.py" 2>/dev/null | tail -1)"
        case "$out" in *"use_case: $2"*) echo "gateway serves $1: $out"; return 0 ;; esac
        sleep 15
    done
    echo "gateway did not serve $1"; return 1
}
restore() {
    wait_idle "restoring the gateway"
    use_gateway current-tool True
    setup_env true true
    echo "restored: current gateway tool, tool documents on, brain on"
}
trap restore EXIT
TASKS="--rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date $DAY --max-steps 60"

setup_env false false
use_gateway upstream-tool False || exit 1
wait_idle "loading padding"
$PY "$SW\\load_lookalike.py" "$SW" "$PADDED" > "$S/up_load.log" 2>&1 || { echo "padding load FAILED"; exit 1; }
tail -1 "$S/up_load.log" | cut -c1-60
for n in 1 2 3; do
    COMMON="$TASKS --keep-padding --corpus $PADDED" run "scale-5000-upstream-tool-$n" "$S/up_5000_$n.log" --arm A-upstream-tool
done
wait_idle "removing padding"
$PY scripts/brain_eval/run_retrieval.py --remove-padding --corpus "$PADDED" --client-credentials .oauth-tokens/admin-bot.json > "$S/up_remove.log" 2>&1
tail -1 "$S/up_remove.log"
echo "upstream tool batch done"

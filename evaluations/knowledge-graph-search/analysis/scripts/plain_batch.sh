#!/bin/bash
# Plain search (arm A: per-tool documents off, brain off) on the look-alike scale corpus and unpadded,
# to pair with the knowledge-graph search runs (arm B) from 2026-12-11.
set -u
export MSYS_NO_PATHCONV=1
REPO="${REPO:-$(git rev-parse --show-toplevel)}"
S="${EVAL_SCRATCH:?set EVAL_SCRATCH, see ../README.md}"
SW="$(cygpath -w "$S")"
cd "$REPO" || exit 1
PY=.venv/Scripts/python.exe
RUNS=evaluations/knowledge-graph-search/runs
DAY="$(date +%F)"
BASE=tests/fixtures/brain_eval/corpus-enterprise.json
PADDED="$SW\\brain-eval-lookalike\\corpus-enterprise-lookalike-5000.json"
eval "$(sed -n '/^restart_registry()/,/^}/p' "$S/arm_c_more.sh")"
eval "$(sed -n '/^eval_processes()/,/^}/p;/^wait_idle()/,/^}/p;/^run()/,/^}/p' "$S/lc_runs.sh")"
setup_env() {  # setup_env <brain true|false> <tool documents true|false>
    if [ "$1" = true ]; then
        printf 'BRAIN_ENABLED=true\nBRAIN_LEARN_INTERVAL_SECONDS=0\nBRAIN_SKILL_LINKS_ENABLED=false\nSEARCH_TOOL_DOCUMENTS_ENABLED=%s\n' "$2" > extra_env/registry.env
    else
        printf 'BRAIN_ENABLED=false\nBRAIN_SKILL_LINKS_ENABLED=false\nSEARCH_TOOL_DOCUMENTS_ENABLED=%s\n' "$2" > extra_env/registry.env
    fi
    wait_idle "setup $1 $2"
    restart_registry || exit 1
    [ "$(docker exec brain-eval-registry-1 printenv SEARCH_TOOL_DOCUMENTS_ENABLED)" = "$2" ] || { echo "tool documents flag not $2"; exit 1; }
    sleep 20
}
TASKS="--rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date $DAY --max-steps 60"

setup_env false false
COMMON="--skip-load --skip-tasks --date $DAY --corpus $BASE" run "scale-retrieval-base-arm-a" "$S/plain_ret_base.log" --arm A
wait_idle "loading padding"
$PY "$SW\\load_lookalike.py" "$SW" "$PADDED" > "$S/plain_load.log" 2>&1 || { echo "padding load FAILED"; exit 1; }
tail -3 "$S/plain_load.log"
COMMON="--skip-load --skip-tasks --keep-padding --date $DAY --corpus $PADDED" run "scale-retrieval-5000-arm-a" "$S/plain_ret_5000.log" --arm A
for n in 1 2 3; do
    COMMON="$TASKS --keep-padding --corpus $PADDED" run "scale-5000-arm-a-$n" "$S/plain_5000_$n.log" --arm A
done
wait_idle "removing padding"
$PY scripts/brain_eval/run_retrieval.py --remove-padding --corpus "$PADDED" --client-credentials .oauth-tokens/admin-bot.json > "$S/plain_remove.log" 2>&1
tail -2 "$S/plain_remove.log"
for n in 1 2 3; do
    COMMON="$TASKS --corpus $BASE" run "plain-arm-a-$n" "$S/plain_base_$n.log" --arm A
done
setup_env true true
echo "plain batch done"

#!/bin/bash
# Skill step tools, live: brain off and on, each with and without BRAIN_SKILL_LINKS_ENABLED,
# three learning-curve runs per arm on the enterprise corpus, arms alternated each round.
set -u
export MSYS_NO_PATHCONV=1
REPO="${REPO:-$(git rev-parse --show-toplevel)}"
S="${EVAL_SCRATCH:?set EVAL_SCRATCH, see ../README.md}"
cd "$REPO" || exit 1
PY=.venv/Scripts/python.exe
RUNS=evaluations/knowledge-graph-search/runs
DAY="$(date +%F)"
eval "$(sed -n '/^restart_registry()/,/^}/p' "$S/arm_c_more.sh")"
eval "$(sed -n '/^eval_processes()/,/^}/p;/^wait_idle()/,/^}/p;/^run()/,/^}/p' "$S/lc_runs.sh")"
COMMON="--rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date $DAY --corpus tests/fixtures/brain_eval/corpus-enterprise.json --max-steps 60"

setup() {  # setup <brain on|off> <links true|false>
    if [ "$1" = on ]; then
        printf 'BRAIN_ENABLED=true\nBRAIN_LEARN_INTERVAL_SECONDS=0\nBRAIN_SKILL_LINKS_ENABLED=%s\n' "$2" > extra_env/registry.env
    else
        printf 'BRAIN_ENABLED=false\nBRAIN_SKILL_LINKS_ENABLED=%s\n' "$2" > extra_env/registry.env
    fi
    wait_idle "setup $1 $2"
    restart_registry || exit 1
    [ "$(docker exec brain-eval-registry-1 printenv BRAIN_SKILL_LINKS_ENABLED)" = "$2" ] || { echo "links flag not $2"; exit 1; }
    sleep 20
}

for n in 1 2 3; do
    setup off false; run "skill-links-arm-b-$n" "$S/sl_b_$n.log" --arm B
    setup off true;  run "skill-links-arm-bl-$n" "$S/sl_bl_$n.log" --arm B+links
    setup on false;  run "skill-links-arm-c-$n" "$S/sl_c_$n.log" --arm C --memory
    setup on true;   run "skill-links-arm-cl-$n" "$S/sl_cl_$n.log" --arm C+links --memory
done
setup on false
echo "all twelve skill-link runs filed"

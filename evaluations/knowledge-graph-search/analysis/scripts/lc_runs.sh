#!/bin/bash
# Learning-curve runs on gemma4:12b at batch 512: arm B and arm C alternated, three of each,
# so any drift in machine speed falls on both arms alike.
#
# Runs must never overlap: they share the GPU, the fake servers on port 9100 and the
# registry's BRAIN_ENABLED switch. An earlier attempt saw the venv launcher return 127
# while the real interpreter kept running, so the next run started on top of it. Here
# every step waits until no eval Python process is left, and a run that files no run.md
# stops the sequence.
set -u
REPO="${REPO:-$(git rev-parse --show-toplevel)}"
S="${EVAL_SCRATCH:?set EVAL_SCRATCH, see ../README.md}"
cd "$REPO" || exit 1
PY=.venv/Scripts/python.exe
RUNS=evaluations/knowledge-graph-search/runs
DAY="$(date +%F)"
eval "$(sed -n '/^restart_registry()/,/^}/p' "$S/arm_c_more.sh")"
COMMON="--rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --date $DAY"

eval_processes() {
    powershell -NoProfile -Command "@(Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -match 'brain_eval' }).Count" | tr -d '\r'
}

wait_idle() {
    local waited=0
    while [ "$(eval_processes)" != "0" ]; do
        [ "$waited" = 0 ] && echo "waiting for eval processes to end before: $1"
        waited=1
        sleep 30
    done
}

brain() {
    local want
    if [ "$1" = "on" ]; then
        want=true
        printf 'BRAIN_ENABLED=true\nBRAIN_LEARN_INTERVAL_SECONDS=0\n' > extra_env/registry.env
    else
        want=false
        printf 'BRAIN_ENABLED=false\n' > extra_env/registry.env
    fi
    wait_idle "brain $1"
    [ "$(docker exec brain-eval-registry-1 printenv BRAIN_ENABLED)" = "$want" ] || restart_registry || exit 1
}

run() {
    local name="$1" log="$2"
    shift 2
    wait_idle "$name"
    rm -rf "$RUNS/$DAY-$name"
    $PY scripts/brain_eval/run_baseline.py --name "$name" $COMMON "$@" > "$log" 2>&1
    local code=$?
    wait_idle "checking $name"
    if [ -f "$RUNS/$DAY-$name/run.md" ]; then
        echo "$name filed (exit $code)"
    else
        echo "$name FAILED (exit $code, no run.md); stopping"
        exit 1
    fi
}

rm -rf "$RUNS/2026-12-05-lc-arm-c-1" "$RUNS/2026-12-05-lc-arm-b-1"
for n in 1 2 3; do
    brain off
    run "lc-arm-b-$n" "$S/lc_arm_b_$n.log" --arm B
    brain on
    run "lc-arm-c-$n" "$S/lc_arm_c_$n.log" --arm C --memory
done
echo "all six runs filed"

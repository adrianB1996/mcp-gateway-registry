#!/bin/bash
# Arm C runs 2 and 3 (brain on), then a third arm B run on the hidden half (brain off).
set -u
REPO="${REPO:-$(git rev-parse --show-toplevel)}"
S="${EVAL_SCRATCH:?set EVAL_SCRATCH, see ../README.md}"
cd "$REPO" || exit 1
PY=.venv/Scripts/python.exe
BASE=evaluations/knowledge-graph-search/runs/2026-12-04-docs-text-arm-b/tasks.json

restart_registry() {
    docker compose -p brain-eval -f docker-compose.yml up -d --no-deps registry 2>&1 | grep -v "not set"
    for _ in $(seq 1 100); do
        if docker logs brain-eval-registry-1 2>&1 | grep -q "Application startup complete" \
            && [ "$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1/health)" = "200" ]; then
            echo "registry ready, BRAIN_ENABLED=$(docker exec brain-eval-registry-1 printenv BRAIN_ENABLED)"
            return 0
        fi
        sleep 3
    done
    echo "registry did not become ready"; return 1
}

for n in 2 3; do
    $PY scripts/brain_eval/run_baseline.py --name brain-arm-c-$n --arm C --memory --skip-load \
        --skip-retrieval --compare-tasks $BASE > "$S/brain_arm_c_$n.log" 2>&1
    echo "arm C run $n exit $?"
done

# Third arm B run, hidden half only, brain off.
printf 'BRAIN_ENABLED=false\n' > extra_env/registry.env
restart_registry || exit 1
$PY "$S/check_flagged_search.py" 2>&1 | grep -v INFO
$PY scripts/brain_eval/run_baseline.py --name brain-arm-b-hidden-3 --arm B --split hidden --skip-load \
    --skip-retrieval --compare-tasks $BASE > "$S/brain_arm_b_3.log" 2>&1
echo "arm B hidden run exit $?"
# Leave the brain on again for later work.
printf 'BRAIN_ENABLED=true\nBRAIN_LEARN_INTERVAL_SECONDS=0\n' > extra_env/registry.env
restart_registry

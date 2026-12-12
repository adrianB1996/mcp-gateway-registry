#!/bin/bash
# Look-alike scale eval: search quality before and after padding the enterprise corpus to
# 5,000 tools, then learning-curve runs per arm on the padded registry. ARMS picks the arms
# (b, c, bl, cl); the padding stays registered for every run and is removed at the end.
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
ARMS="${ARMS:-b c}"
eval "$(sed -n '/^restart_registry()/,/^}/p' "$S/arm_c_more.sh")"
eval "$(sed -n '/^eval_processes()/,/^}/p;/^wait_idle()/,/^}/p;/^run()/,/^}/p' "$S/lc_runs.sh")"
eval "$(sed -n '/^setup()/,/^}/p' "$S/skill_links_batch.sh")"
COMMON="--rounds --model gemma4:12b --num-batch 512 --skip-load --skip-retrieval --keep-padding --date $DAY --corpus $PADDED --max-steps 60"

# Resume after a pause: padding is still registered; only C-3 and C+links-3 remain.
setup on false; run "scale-5000-arm-c-3" "$S/scale_c_3.log" --arm C --memory
setup on true;  run "scale-5000-arm-cl-3" "$S/scale_cl_3.log" --arm C+links --memory
wait_idle "removing padding"
$PY scripts/brain_eval/run_retrieval.py --remove-padding --corpus "$PADDED" --client-credentials .oauth-tokens/admin-bot.json > "$S/scale_remove.log" 2>&1
tail -2 "$S/scale_remove.log"
setup on false
echo "scale batch done"

#!/bin/bash
# Faz 8: baselines on the DexDiff-like scenarios (same grid/seeds as tools/run_faz8_dexdiff.sh: 2/5/10 mm x {box, disk} x 50, seeds 800000+).
# Results: results/faz8/dexdiff_<cond>/<scenario>/plan_*.jsonl. usage: tools/run_faz8_dexdiff_baselines.sh [cond ...]
cd "$(dirname "$0")/.."
export PYTHONPATH=.
declare -A ARGS=(
  [no_recovery]="--cond fixed_grip --no-recovery"
  [open_loop]="--cond fixed_grip --open-loop"
  [slide_verify]="--cond slide_fixed --no-recovery --monitor none"
  [slide_open]="--cond slide_fixed --open-loop"
)
CONDS=(no_recovery open_loop slide_verify slide_open)
[ $# -gt 0 ] && CONDS=("$@")
mkdir -p results/faz8/dexdiff_logs
for cond in "${CONDS[@]}"; do
  for sc in basic empty broad surround; do
    out=results/faz8/dexdiff_$cond/$sc
    for i in $(seq 1 80); do
      nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py ${ARGS[$cond]} --grip 20 --scenario $sc --thick 2 5 10 --seed0 800000 --n 50 --max-new 25 --out-dir $out >> results/faz8/dexdiff_logs/${cond}_$sc.log 2>&1
      tail -n 3 results/faz8/dexdiff_logs/${cond}_$sc.log | grep -q '^done' && break
    done
    echo "$cond/$sc rows=$(cat $out/plan_*.jsonl 2>/dev/null | wc -l)" >> results/faz8/dexdiff_logs/progress.txt
  done
done
echo BASELINES_DONE >> results/faz8/dexdiff_logs/progress.txt

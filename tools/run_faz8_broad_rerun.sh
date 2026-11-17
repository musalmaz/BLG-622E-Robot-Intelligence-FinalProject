#!/bin/bash
# Faz 8: Broad re-run with the reachable band (env.thin.broad_pusher_y_min), full system + 4 baselines. Old band kept in broad_oldband/.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
tools/run_faz8_dexdiff.sh broad
declare -A ARGS=(
  [no_recovery]="--cond fixed_grip --no-recovery"
  [open_loop]="--cond fixed_grip --open-loop"
  [slide_verify]="--cond slide_fixed --no-recovery --monitor none"
  [slide_open]="--cond slide_fixed --open-loop"
)
for cond in no_recovery open_loop slide_verify slide_open; do
  out=results/faz8/dexdiff_$cond/broad
  for i in $(seq 1 80); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py ${ARGS[$cond]} --grip 20 --scenario broad --thick 2 5 10 --seed0 800000 --n 50 --max-new 25 --out-dir $out >> results/faz8/dexdiff_logs/${cond}_broad.log 2>&1
    tail -n 3 results/faz8/dexdiff_logs/${cond}_broad.log | grep -q '^done' && break
  done
  echo "$cond/broad rows=$(cat $out/plan_*.jsonl 2>/dev/null | wc -l)" >> results/faz8/dexdiff_logs/progress.txt
done
echo BROAD_RERUN_DONE >> results/faz8/dexdiff_logs/progress.txt

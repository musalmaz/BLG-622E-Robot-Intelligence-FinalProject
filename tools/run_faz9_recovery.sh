#!/bin/bash
# Phase 9.6: closed loop (rule monitor + re-measure / re-select / restart, 2 retries) vs no recovery, same seeds 990000+ (30 per scene),
# first-attempt grasp error at the level the sweep (results/faz9/perturb_sweep) found to fail ~half or more of open-loop attempts.
# Simulator features (isolates the loop from perception). -> results/faz9/recovery/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/recovery; log=$out/run.log; mkdir -p $out
run() {
  for i in $(seq 1 20); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill auto --perception oracle --n 30 --seed0 990000 \
      --max-new 60 --out-dir $out "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
for rec in "--monitor rule" "--monitor none --no-recovery"; do
  run --scene pen_table --shapes pen --thick 8 --perturb-grasp 50 $rec
  run --scene plate_table --shapes plate --thick 3 --perturb-grasp 25 $rec
  run --scene pen_holder --shapes pen --thick 8 --perturb-grasp 15 $rec
done
echo REC_DONE >> $log

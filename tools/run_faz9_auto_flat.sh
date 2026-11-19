#!/bin/bash
# Phase 9.3: fixed-priority selection (A from h_e >= 7 mm, else C) on the Phase 8 final-validation scenes at 7 and 10 mm (SGBM, rule monitor
# for C), paired with results/faz8/final/rule (C only). -> results/faz9/auto_flat/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/auto_flat; log=$out/run.log; mkdir -p $out
for i in $(seq 1 60); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill auto --config configs/final.yaml --perception sgbm --monitor rule \
    --thick 7 10 --n 50 --seed0 900000 --max-new 15 --out-dir $out >> $log 2>&1
  tail -n 3 $log | grep -q '^done' && break
done
echo AUTO_DONE >> $log

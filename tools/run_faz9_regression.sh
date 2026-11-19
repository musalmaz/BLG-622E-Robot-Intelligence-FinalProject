#!/bin/bash
# Phase 9.0 regression: the edge slide behind the skill interface (eval_skills.py, scene probe ON) must reproduce the Phase 8 final system
# (eval_planner.py --cond fixed_grip, results/faz8/final/rule) episode by episode on the same seeds. -> results/faz9/regression/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
N=${N:-4}
out=results/faz9/regression; log=$out/run.log
for i in $(seq 1 60); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill edge_slide --config configs/final.yaml --perception sgbm --monitor rule --n $N --seed0 900000 --max-new 15 --out-dir $out >> $log 2>&1
  tail -n 3 $log | grep -q '^done' && break
done
echo REGRESSION_DONE >> $log

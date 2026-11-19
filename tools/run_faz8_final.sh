#!/bin/bash
# Faz 8: final system validation on FRESH seeds (900000-900049, not used in any design choice): 5 thicknesses x {box, disk} x 50 = 500 episodes
# per variant. Final system = configs/final.yaml (SGBM stereo + grip_20 feedback + closed-loop recovery, no planner); variants differ only in the
# monitor: rule | learned (trained on SGBM failure data). -> results/faz8/final/<variant>/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz8/final/logs
for v in rule learned; do
  out=results/faz8/final/$v; log=results/faz8/final/logs/$v.log
  for i in $(seq 1 120); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --config configs/final.yaml --cond fixed_grip --grip 20 --perception sgbm --monitor $v --n 50 --seed0 900000 --max-new 15 --out-dir $out >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
  echo "final/$v rows=$(cat $out/plan_*.jsonl | wc -l)" >> results/faz8/final/logs/progress.txt
done
echo FINAL_DONE >> results/faz8/final/logs/progress.txt

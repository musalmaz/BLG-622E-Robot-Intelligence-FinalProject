#!/bin/bash
# Cloth skill G: success of the fixed first pinch (no monitor, no retry) on fresh seeds, flat / folded x 3 / 1.5 mm.
#   N=30 tools/run_cloth_first.sh -> results/cloth_first/<scene>/open.jsonl
cd "$(dirname "$0")/.."
export PYTHONPATH=.
for s in "flat_3mm false 0.0015" "fold_3mm true 0.0015" "flat_1.5mm false 0.00075" "fold_1.5mm true 0.00075"; do
  set -- $s
  nice -n 10 conda run --no-capture-output -n robosuite_env python tools/cloth_eval.py --cond open --press 2 --n ${N:-30} --seed0 770000 \
    --out results/cloth_first/$1 --set env.thin.cloth_fold=$2 env.thin.cloth_radius=$3 >> results/cloth_first/run.log 2>&1
done

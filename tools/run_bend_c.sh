#!/bin/bash
# Edge slide (C, Phase 8 full system: noisy depth + learned monitor + recovery + grip_20) on deformable sheets
# (env.thin.bend_stiffness, thinobj/env/objects.py bendable_box_object): plain box 2 / 3 mm, 20 seeds each, stiffness 0 (rigid) .. 1e-4.
# Results: results/bend/k_<stiffness>/plan_fixed_grip_g20.jsonl. Waits for the GSO pool run (one GPU process at a time).
cd "$(dirname "$0")/.."
export PYTHONPATH=.
while pgrep -x -f "/bin/bash tools/run_gso_pool.sh" > /dev/null; do sleep 30; done   # exact match: a shell whose command text merely mentions the script must not count
for k in ${KS:-0 1e-1 1e-2 1e-3 1e-4}; do   # YAML reads 1e-2 as a string: thin_lift casts it to float
  out=results/bend/k_$k
  mkdir -p $out
  for i in $(seq 1 20); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond fixed_grip --grip 20 --shapes box --thick 2 3 \
      --seed0 810000 --n 20 --max-new 25 --out-dir $out --set env.thin.object_style=plain env.thin.bend_stiffness=$k >> $out/run.log 2>&1
    tail -n 3 $out/run.log | grep -q '^done' && break
  done
done
echo finished > results/bend/finished.txt

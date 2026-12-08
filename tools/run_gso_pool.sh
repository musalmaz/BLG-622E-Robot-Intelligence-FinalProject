#!/bin/bash
# Google Scanned Objects pool (thinobj.env.pools.GSO): the same run as the Phase 8 generalisation pools
# (full system, noisy depth + learned monitor + recovery + grip_20, box, 2/3/5/7/10 mm x 50 episodes, seeds 800000+).
# Results: results/gso/plan_fixed_grip_g20.jsonl (one row per episode, with the asset name), results/gso/run.log
# usage: tools/run_gso_pool.sh            (MUJOCO_GL=osmesa tools/run_gso_pool.sh renders without the GPU)
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/gso
mkdir -p $out
for i in $(seq 1 60); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond fixed_grip --grip 20 --pool gso --shapes box \
    --seed0 800000 --n 50 --max-new 25 --out-dir $out >> $out/run.log 2>&1
  tail -n 3 $out/run.log | grep -q '^done' && break
done
echo "rows=$(wc -l < $out/plan_fixed_grip_g20.jsonl)" >> $out/run.log

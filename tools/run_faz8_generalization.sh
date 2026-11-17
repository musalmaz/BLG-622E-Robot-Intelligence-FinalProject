#!/bin/bash
# Faz 8 generalisation: full system (noisy depth + learned monitor + recovery + grip_20) on FlatLab pools (box only), 50 episodes per
# thickness (2,3,5,7,10 mm) and pool = 250 per pool, seeds 800000+. Waits for the ablation queue (one GPU process at a time).
# Results: results/faz8/gen_<pool>/plan_*.jsonl. usage: tools/run_faz8_generalization.sh [pool ...]
cd "$(dirname "$0")/.."
export PYTHONPATH=.
POOLS=(seen unseen_instance unseen_class knife)
[ $# -gt 0 ] && POOLS=("$@")
while pgrep -f run_faz8_ablations.sh > /dev/null; do sleep 60; done
mkdir -p results/faz8/logs
for pool in "${POOLS[@]}"; do
  out=results/faz8/gen_$pool
  for i in $(seq 1 60); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond fixed_grip --grip 20 --pool $pool --shapes box --seed0 800000 --n 50 --max-new 25 --out-dir $out >> results/faz8/logs/gen_$pool.log 2>&1
    tail -n 3 results/faz8/logs/gen_$pool.log | grep -q '^done' && break
  done
  echo "gen_$pool rows=$(cat $out/plan_*.jsonl 2>/dev/null | wc -l)" >> results/faz8/logs/progress.txt
done

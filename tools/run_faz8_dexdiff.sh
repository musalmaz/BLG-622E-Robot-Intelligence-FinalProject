#!/bin/bash
# Faz 8: DexDiff-like scenarios (basic, empty, broad, surround) x thickness 2/5/10 mm x {box, disk}, 50 episodes per cell, seeds 800000+.
# System = full (noisy depth + learned monitor + recovery + feedback mode grip_20). Results: results/faz8/dexdiff/<scenario>/plan_*.jsonl.
# usage: tools/run_faz8_dexdiff.sh [scenario ...]
cd "$(dirname "$0")/.."
export PYTHONPATH=.
SCEN=(basic empty broad surround)
[ $# -gt 0 ] && SCEN=("$@")
mkdir -p results/faz8/dexdiff/logs
for sc in "${SCEN[@]}"; do
  out=results/faz8/dexdiff/$sc
  for i in $(seq 1 80); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond fixed_grip --grip 20 --scenario $sc --thick 2 5 10 --seed0 800000 --n 50 --max-new 25 --out-dir $out >> results/faz8/dexdiff/logs/$sc.log 2>&1
    tail -n 3 results/faz8/dexdiff/logs/$sc.log | grep -q '^done' && break
  done
  echo "$sc rows=$(cat $out/plan_*.jsonl 2>/dev/null | wc -l)" >> results/faz8/dexdiff/logs/progress.txt
done
echo DEXDIFF_DONE >> results/faz8/dexdiff/logs/progress.txt

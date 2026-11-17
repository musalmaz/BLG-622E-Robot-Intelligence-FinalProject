#!/bin/bash
# Faz 8 ablations: 50 episodes per (shape, thickness) = 500 per condition, seeds 800000-800049 (same seeds in every condition).
# Base system: noisy depth + learned monitor + recovery + planner fixed_grip 20 mm. Results: results/faz8/<name>/plan_*.jsonl (resumable).
# usage: tools/run_faz8_ablations.sh [name ...]   (default: all, one process at a time because of the 4 GB GPU)
cd "$(dirname "$0")/.."
export PYTHONPATH=.
N=50
declare -A ARGS=(
  [full]="--cond fixed_grip"
  [no_recovery]="--cond fixed_grip --no-recovery"
  [no_torque]="--cond fixed_grip --no-torque"
  [no_width]="--cond fixed_grip --no-width"
  [no_torque_width]="--cond fixed_grip --no-torque --no-width"
  [monitor_rule]="--cond fixed_grip --monitor rule"
  [planner_rule]="--cond rule"
  [planner_nogeom]="--cond rule_nogeom"
  [oracle]="--cond fixed_grip --perception oracle"
  [sgbm]="--cond fixed_grip --perception sgbm"
  [oracle_monrule]="--cond fixed_grip --perception oracle --monitor rule"
  [oracle_monnone]="--cond fixed_grip --perception oracle --monitor none"
  [open_loop]="--cond fixed_grip --open-loop"
  [slide_open]="--cond slide_fixed --open-loop"
  [slide_verify]="--cond slide_fixed --no-recovery --monitor none"
  [open_loop_sgbm]="--cond fixed_grip --open-loop --perception sgbm"
)
ORDER=(full no_recovery no_torque no_width no_torque_width monitor_rule planner_rule planner_nogeom oracle sgbm)
[ $# -gt 0 ] && ORDER=("$@")
mkdir -p results/faz8/logs
for name in "${ORDER[@]}"; do
  out=results/faz8/$name
  for i in $(seq 1 60); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py ${ARGS[$name]} --grip 20 --seed0 800000 --n $N --max-new 25 --out-dir $out >> results/faz8/logs/$name.log 2>&1
    tail -n 3 results/faz8/logs/$name.log | grep -q '^done' && break
  done
  echo "$name rows=$(cat $out/plan_*.jsonl 2>/dev/null | wc -l)" >> results/faz8/logs/progress.txt
done

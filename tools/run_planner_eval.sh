#!/bin/bash
# Faz 7: planlayici kosullari, TEK SEFERDE BIR (GPU render cakismasi). Devam edilebilir. Kosullar argumandan: ornek `fixed_shallow rule best`
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
for cond in "$@"; do
  for i in $(seq 1 40); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond $cond --max-new 25 >> results/faz7/logs/plan_$cond.log 2>&1
    tail -n 3 results/faz7/logs/plan_$cond.log | grep -q '^done' && break
  done
done
date > results/faz7/finished_planner.txt

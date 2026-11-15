#!/bin/bash
# Faz 7: thin_threshold duzeltmesinin dogrulamasi, YENI tohumlar (700000+); kosullar rule ve fixed_shallow. Devam edilebilir.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/thr4/logs
for cond in rule fixed_shallow; do
  for i in $(seq 1 30); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond $cond --seed0 700000 --thick 3 5 7 --n 10 --max-new 25 --out-dir results/faz7/thr4 >> results/faz7/thr4/logs/$cond.log 2>&1
    tail -n 3 results/faz7/thr4/logs/$cond.log | grep -q '^done' && break
  done
done
date > results/faz7/thr4/finished.txt

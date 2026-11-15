#!/bin/bash
# Faz 7: thin_threshold=2.5 mm dogrulamasi, YENI tohumlar (700000+), rule kosulu, tum kalinliklar. Devam edilebilir.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/thr25/logs
for i in $(seq 1 30); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond rule --seed0 700000 --thick 2 3 5 7 10 --n 10 --max-new 25 --out-dir results/faz7/thr25 >> results/faz7/thr25/logs/rule.log 2>&1
  tail -n 3 results/faz7/thr25/logs/rule.log | grep -q '^done' && break
done
date > results/faz7/thr25/finished.txt

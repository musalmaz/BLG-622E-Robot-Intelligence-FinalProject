#!/bin/bash
# Faz 7: ince overhang_frac taramasi (oracle) -- gorulen boyut (0.85-1.15) ve gorulmeyen boyut (1.2-1.35). GPU bos olunca (VLM kosulari bitince) baslar.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
until [ -f results/faz7/finished_vlm.txt ]; do sleep 30; done
for sc in "0.85 1.15 seen" "1.2 1.35 unseen"; do
  set -- $sc
  for i in $(seq 1 80); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_strategies.py --fracs 0.3 0.4 0.5 0.6 0.7 0.8 --scale $1 $2 --n 15 --thick 2 5 10 --out results/faz7/frac_$3.jsonl --max-new 40 >> results/faz7/logs/frac_$3.log 2>&1
    tail -n 3 results/faz7/logs/frac_$3.log | grep -q '^done' && break
  done
done
date > results/faz7/finished_frac.txt

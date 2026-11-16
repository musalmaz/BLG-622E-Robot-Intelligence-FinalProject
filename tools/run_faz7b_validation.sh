#!/bin/bash
# Faz 7b dogrulama: feedback modu (grip_20) yeni tohumlarda (700000+) ve stereo algida (sgbm / ffs), rule ile eslestirilmis.
# usage: tools/run_faz7b_validation.sh <perception> <cond> [n] [monitor]   ornek: noisy_depth fixed_grip 10 ; ffs rule 10 none
# Sonuc: results/faz7/val/<perception>/plan_*.jsonl. Devam edilebilir; GPU icin tek seferde bir surec.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
per=$1; cond=$2; n=${3:-10}; mon=${4:-learned}
out=results/faz7/val/$per; [ "$mon" != learned ] && out=${out}_mon$mon; mkdir -p $out results/faz7/logs
for i in $(seq 1 60); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond $cond --grip 20 --perception $per --monitor $mon --seed0 700000 --n $n --max-new 25 --out-dir $out >> results/faz7/logs/val_${per}_${mon}_${cond}.log 2>&1
  tail -n 3 results/faz7/logs/val_${per}_${mon}_${cond}.log | grep -q '^done' && break
done
date > $out/finished_${cond}.txt

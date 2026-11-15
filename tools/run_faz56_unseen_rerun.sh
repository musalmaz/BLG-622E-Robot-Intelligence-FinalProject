#!/bin/bash
# thin_threshold duzeltmesi (0.0035 -> 0.0025) sonrasi: 3 mm (gorulmeyen kalinlik) iceren test_unseen verisini ve Faz 5/6 sonuclarini yeniler.
# Faz 7 yeniden kosusu (finished_rerun.txt) bitince baslar. Eski veri/sonuclar old_thr35 klasorlerine yedeklenir. Devam edilebilir (yedekleme yalniz bir kez).
# Adimlar: 1) test_unseen toplama (400000.., 200 bolum)  2) eval_monitor (gru, mlp)  3) eval_recovery test_unseen off/learned
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
until [ -f results/faz7/finished_rerun.txt ]; do sleep 60; done
mkdir -p data/failure/old_thr35 results/faz5/old_thr35 results/faz6/old_thr35 data/failure/logs results/faz6/logs
if [ ! -f data/failure/old_thr35/backup_done ]; then
  mv data/failure/test_unseen_a.npz data/failure/old_thr35/ 2>/dev/null
  mv data/failure/parts/test_unseen_a data/failure/old_thr35/parts_test_unseen_a 2>/dev/null
  cp results/faz5/monitor_eval*.json results/faz5/old_thr35/
  mv results/faz6/test_unseen_*.jsonl results/faz6/old_thr35/ 2>/dev/null
  cp results/faz6/summary.json results/faz6/old_thr35/
  touch data/failure/old_thr35/backup_done
fi
for try in $(seq 1 400); do
  nice -n 19 python collect_failures.py --split test_unseen --n 200 --seed0 400000 --shard a >> data/failure/logs/test_unseen_a_rerun.log 2>&1
  [ -f data/failure/test_unseen_a.npz ] && break
  sleep 2
done
nice -n 10 python eval_monitor.py --model data/monitor/gru.pt --out results/faz5/monitor_eval_gru.json > results/faz5/logs_eval_gru.txt 2>&1
nice -n 10 python eval_monitor.py --model data/monitor/mlp.pt --out results/faz5/monitor_eval_mlp.json > results/faz5/logs_eval_mlp.txt 2>&1
printf "test_unseen off\ntest_unseen learned\n" | xargs -P 2 -L 1 bash -c '
  for try in $(seq 1 200); do
    nice -n 19 python eval_recovery.py --split $0 --cond $1 --n 200 >> results/faz6/logs/$0_$1.log 2>&1
    tail -n 3 results/faz6/logs/$0_$1.log | grep -q "^done" && break
    sleep 2
  done'
python summarize_recovery.py > results/faz6/summary_unseen_rerun.md 2>&1
date > results/faz6/finished_unseen_rerun.txt

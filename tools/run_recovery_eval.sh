#!/bin/bash
# Phase 6: recovery on/off comparison on the Phase 4 test splits (same seeds / perturbations).
# Gentle + RESUMABLE: 2 jobs at a time, lowest priority; per-episode results in results/faz6/*.jsonl; each process exits after
# 25 new episodes (memory leak) and is restarted until it prints `done`. After a restart just run this script again.
# Marker: results/faz6/finished.txt
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz6/logs
rm -f results/faz6/finished.txt
JOBS="test_seen off
test_seen fsm
test_seen rule
test_seen learned
test_unseen off
test_unseen learned"
echo "$JOBS" | xargs -P 2 -L 1 bash -c '
  for try in $(seq 1 200); do
    nice -n 19 python eval_recovery.py --split $0 --cond $1 --n 200 >> results/faz6/logs/$0_$1.log 2>&1
    tail -n 3 results/faz6/logs/$0_$1.log | grep -q "^done" && break
    sleep 2
  done'
date > results/faz6/finished.txt

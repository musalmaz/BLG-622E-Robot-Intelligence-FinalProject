#!/bin/bash
# Phase 4 failure dataset in the FlatLab scene (noisy_depth perception, no recovery; deliberate perturbations).
#   train      3 shards x 400 episodes   seeds 100000.. / 110000.. / 120000..   (seen assets)
#   val        200                       seeds 200000..                         (seen assets)
#   test_seen  200                       seeds 300000..                         (seen assets, new seeds)
#   test_unseen 200                      seeds 400000..                         (held-out assets, 3/7 mm, larger sizes)
# Gentle on the PC: 2 jobs at a time, lowest CPU priority. RESUMABLE: every episode is checkpointed under
# data/failure/parts/, so after a restart just run this script again (finished shards are skipped).
# Output: data/failure/<split>_<shard>.npz ; logs data/failure/logs/ (appended). Marker: data/failure/finished.txt
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p data/failure/logs
rm -f data/failure/finished.txt
JOBS="train 400 100000 a
train 400 110000 b
train 400 120000 c
val 200 200000 a
test_seen 200 300000 a
test_unseen 200 400000 a"
echo "$JOBS" | xargs -P 2 -L 1 bash -c '
  [ -f data/failure/$0_$3.npz ] && exit 0
  # the process leaks memory (~100 MB/episode) and exits every --max-new episodes (or gets OOM-killed); the per-episode checkpoints make a retry cheap
  for try in $(seq 1 400); do
    nice -n 19 python collect_failures.py --split $0 --n $1 --seed0 $2 --shard $3 >> data/failure/logs/$0_$3.log 2>&1
    rc=$?; [ -f data/failure/$0_$3.npz ] && break
    [ $rc -ne 0 ] && echo "[retry $try] exit code $rc" >> data/failure/logs/$0_$3.log
    sleep 2
  done'
[ -f data/failure/test_unseen_a.npz ] && [ -f data/failure/train_c.npz ] && date > data/failure/finished.txt

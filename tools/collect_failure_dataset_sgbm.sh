#!/bin/bash
# Faz 8: failure dataset with SGBM stereo perception (same splits/seeds/perturbations as tools/collect_failure_dataset.sh, which used
# noisy depth) -> data/failure_sgbm/, to retrain the learned monitor on the perception it is deployed with. Resumable.
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
OUT=data/failure_sgbm
mkdir -p $OUT/logs
rm -f $OUT/finished.txt
JOBS="train 400 100000 a
train 400 110000 b
train 400 120000 c
val 200 200000 a
test_seen 200 300000 a
test_unseen 200 400000 a"
echo "$JOBS" | xargs -P 1 -L 1 bash -c '
  [ -f data/failure_sgbm/$0_$3.npz ] && exit 0
  for try in $(seq 1 400); do
    nice -n 19 python collect_failures.py --split $0 --n $1 --seed0 $2 --shard $3 --perception sgbm --max-new 10 --out data/failure_sgbm >> data/failure_sgbm/logs/$0_$3.log 2>&1
    rc=$?; [ -f data/failure_sgbm/$0_$3.npz ] && break
    [ $rc -ne 0 ] && echo "[retry $try] exit code $rc" >> data/failure_sgbm/logs/$0_$3.log
    sleep 2
  done'
[ -f $OUT/test_unseen_a.npz ] && [ -f $OUT/train_c.npz ] && date > $OUT/finished.txt

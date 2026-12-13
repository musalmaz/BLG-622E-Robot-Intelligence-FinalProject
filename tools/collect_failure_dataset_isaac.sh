#!/usr/bin/env bash
# Roadmap I4 item 3: Isaac failure dataset (same splits and seeds as tools/collect_failure_dataset_sgbm.sh), P jobs in parallel.
#   P=2 bash tools/collect_failure_dataset_isaac.sh        (resumable: rerun to continue)
set -u
cd "$(dirname "$0")/.."
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
OUT=${OUT:-data/failure_isaac_v2}
mkdir -p "$OUT/logs"
printf '%s\n' "train 400 100000 a" "train 400 110000 b" "train 400 120000 c" "val 200 200000 a" "test_seen 200 300000 a" \
              "test_unseen 200 400000 a" |
  xargs -P "${P:-2}" -L 1 bash -c 'for try in 1 2 3; do "'"$PY"'" isaac/collect_failures_isaac.py --split $0 --n $1 --seed0 $2 --shard $3 --out "'"$OUT"'" 2>&1 | grep --line-buffered -E "^\[col\]|Traceback|rror:" >> "'"$OUT"'/logs/$0_$3.log"; [ -f "'"$OUT"'/$0_$3.npz" ] && break; done'

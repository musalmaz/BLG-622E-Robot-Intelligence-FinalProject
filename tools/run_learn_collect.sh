#!/usr/bin/env bash
# Random-parameter data for the learned skill L (isaac/collect_learn.py), training split, one shard per call.
#   tools/run_learn_collect.sh <shard name> <seed0> <n> [extra collect_learn.py args]
cd "$(dirname "$0")/.."
name=$1; seed0=$2; n=$3; shift 3
OUT=results/isaac/learn/$name; mkdir -p $OUT results/isaac/clips/learn
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
$PY isaac/collect_learn.py --pool learn_train --n $n --seed0 $seed0 --out $OUT \
  --video "results/isaac/clips/learn/${name}_{obj}_{t}_{seed}.mp4" --max-videos 3 "$@" 2>&1 \
  | grep --line-buffered -E "^\[learn\]|Traceback|rror:" >> $OUT.log

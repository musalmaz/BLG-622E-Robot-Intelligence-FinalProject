#!/usr/bin/env bash
# I5 generalisation: FlatLab pools seen / unseen_instance / unseen_class (isaac/run_pools.py), all pool objects (flat or not),
# 250 episodes per pool (50 seeds x 5 thicknesses), seeds 900000+, final Isaac system (rule monitor + recovery) and no_recovery.
# Resumable. One clip per (pool, thickness) in the rule condition. P = parallel Isaac processes.
cd "$(dirname "$0")/.."
OUT=${OUT:-results/isaac/i5}; CL=${CL:-results/isaac/clips/i5}; mkdir -p $OUT $CL
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
for c in ${CONDS:-rule no_recovery}; do
  for p in ${POOLS:-seen unseen_instance unseen_class}; do
    v=""; [ $c = rule ] && v="--video $CL/${c}_{pool}_{t}_{seed}.mp4 --max-videos 1"
    echo "$c $p${v:+ $v}"   # no trailing blank: xargs -L treats it as a line continuation
  done
done | xargs -P ${P:-3} -L 1 bash -c 'c=$0; p=$1; shift; '"$PY"' isaac/run_closed_loop.py --cond $c --pools $p --n 50 "$@" --out '"$OUT"'/${c}_$p 2>&1 | grep --line-buffered -E "^\[i4\]|Traceback|rror:" >> '"$OUT"'/${c}_$p.log'

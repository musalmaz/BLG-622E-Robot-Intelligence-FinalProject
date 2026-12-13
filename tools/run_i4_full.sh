#!/usr/bin/env bash
# I4 full run: 5 conditions x 500 episodes (n=50 seeds x 5 thicknesses x 2 flat pools), seeds 900000+.
# Resumable (run_closed_loop.py skips finished episodes). P = parallel Isaac processes.
cd "$(dirname "$0")/.."
OUT=${OUT:-results/isaac/i4_full}; mkdir -p $OUT
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
printf '%s\n' \
  "open_loop|--cond open_loop" \
  "no_recovery|--cond no_recovery" \
  "rule|--cond rule" \
  "learned_zeroshot|--cond learned --cl model=data/monitor/gru_sgbm.pt" \
  "learned_isaac|--cond learned --cl model=data/monitor/gru_isaac_v2.pt" |
xargs -P ${P:-3} -I{} bash -c 'name=${1%%|*}; args=${1#*|}; '"$PY"' isaac/run_closed_loop.py $args --n 50 --out '"$OUT"'/$name 2>&1 | grep --line-buffered -E "^\[i4\]|Traceback|rror:" >> '"$OUT"'/$name.log' _ {}

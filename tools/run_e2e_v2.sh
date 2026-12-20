#!/usr/bin/env bash
# E2E second round (seeds 930000+, same as tools/run_e2e.sh): pen family with the in-fixture-fraction classifier and Isaac skill order,
# and the only-C baseline (edge_slide forced) on the plate / pen / cloth families. plate_isaac is started separately.
cd "$(dirname "$0")/.."
OUT=results/isaac/e2e; CL=results/isaac/clips/e2e; mkdir -p $OUT $CL
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
printf '%s\n' "pen_isaac|--family pen --n 10 --order isaac --max-videos 2" \
  "only_c_plate|--family plate --n 10 --force edge_slide --max-videos 1" \
  "only_c_pen|--family pen --n 10 --force edge_slide --max-videos 1" \
  "only_c_cloth|--family cloth --n 10 --force edge_slide --max-videos 1" |
xargs -P ${P:-2} -I{} bash -c 'name=${1%%|*}; args=${1#*|}; '"$PY"' isaac/run_e2e.py $args --out '"$OUT"'/$name --video '"$CL"'/${name}_{obj}_{t}_{seed}.mp4 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|rror:" >> '"$OUT"'/$name.log' _ {}

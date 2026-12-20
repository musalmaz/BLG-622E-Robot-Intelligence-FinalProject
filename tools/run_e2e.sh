#!/usr/bin/env bash
# Isaac end-to-end runs (isaac/run_e2e.py): scene class -> applicability -> fixed-priority selector -> skill + closed loop. Seeds 930000+.
# flat: 10 FlatLab objects x {2,5,7,10,12} mm x n=5 (250); plate / pen / cloth: 5 objects x n=10 (50 each).
# only_c: edge slide C forced on the same flat scenes (the only-C baseline, paired). Resumable; P = parallel Isaac processes.
cd "$(dirname "$0")/.."
OUT=${OUT:-results/isaac/e2e}; CL=${CL:-results/isaac/clips/e2e}; mkdir -p $OUT $CL
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
printf '%s\n' \
  "flat|--family flat --n 5" \
  "plate|--family plate --n 10" \
  "pen|--family pen --n 10" \
  "cloth|--family cloth --n 10" \
  "only_c_flat|--family flat --n 5 --force edge_slide --max-videos 0" |
xargs -P ${P:-3} -I{} bash -c 'name=${1%%|*}; args=${1#*|}; '"$PY"' isaac/run_e2e.py $args --out '"$OUT"'/$name --video '"$CL"'/${name}_{obj}_{t}_{seed}.mp4 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|rror:" >> '"$OUT"'/$name.log' _ {}

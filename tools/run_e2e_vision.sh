#!/usr/bin/env bash
# Camera-only perception (run_e2e.py --vision; start tools/vision_server.py first) against the simulator's masks: same fresh episodes.
cd "$(dirname "$0")/.."
OUT=${OUT:-results/isaac/e2e_vision/test}; mkdir -p $OUT
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
{ for c in ${CONDS:-vision sim}; do f=""; [ $c = vision ] && f="--vision --select rule --locate detector"
  echo "pen_$c|--family pen --n 10 $f"; echo "plate_$c|--family plate --n 5 $f"; echo "cloth_$c|--family cloth --n 5 $f"
  for t in 2 7; do echo "rigid${t}_$c|--family flat --pool rigid_all --n ${RN:-1} --thickness $t $f"; done; done; } |
xargs -P ${P:-3} -I{} bash -c 'name=${1%%|*}; args=${1#*|}; '"$PY"' isaac/run_e2e.py $args --order learned --seed0 ${SEED0:-980000} --out '"$OUT"'/$name 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|rror:|Timeout|File .*isaac/" >> '"$OUT"'/$name.log' _ {}

#!/usr/bin/env bash
# Robustness of the camera-only system (start tools/vision_server.py first): the same fresh episodes without and with the errors of isaac/real_noise.py.
cd "$(dirname "$0")/.."
OUT=${OUT:-results/isaac/robust/test}; mkdir -p $OUT; S0=${SEED0:-987000}
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
{ for c in ${CONDS:-none calib image scene sensor calib,image,scene,sensor}; do f=""; [ $c != none ] && f="--noise $c"; n=${c//,/+}
  echo "pen_$n|--family pen --n ${NP:-4} --seed0 $S0 $f"; echo "plate_$n|--family plate --n ${NL:-4} --seed0 $S0 $f"; echo "cloth_$n|--family cloth --n ${NC:-2} --seed0 $S0 $f"
  # another placement for each thickness: all objects of one seed stand at the same place
  echo "rigid2_$n|--family flat --pool rigid_all --n 1 --thickness 2 --seed0 $S0 $f"; echo "rigid7_$n|--family flat --pool rigid_all --n 1 --thickness 7 --seed0 $((S0 + 1)) $f"; done; } |
xargs -P ${P:-3} -I{} bash -c 'name=${1%%|*}; args=${1#*|}; '"$PY"' isaac/run_e2e.py $args --order learned --vision --select rule --locate detector '"$EXTRA"' --out '"$OUT"'/$name 2>&1 | grep --line-buffered -E "^\[e2e\]|^\[noise|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> '"$OUT"'/$name.log' _ {}

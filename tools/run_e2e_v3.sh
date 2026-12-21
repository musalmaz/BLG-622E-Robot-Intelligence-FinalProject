#!/usr/bin/env bash
# E2E third round: learned edge-pinch skill L (isaac/e2e.py order "learned", model e2e.L_POLICY) on the e2e seeds 930000+
# (paired with results/isaac/e2e/{flat,plate_isaac,pen_isaac}), and all 84 rigid FlatLab objects (pool rigid_all, non-flat ones
# included) with the isaac order and with the learned order. Cloth is unchanged by the learned order (results/isaac/e2e/cloth).
cd "$(dirname "$0")/.."
OUT=results/isaac/e2e_v3; CL=results/isaac/clips/e2e_v3; mkdir -p $OUT $CL
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
printf '%s\n' "flat_learned|--family flat --n 5 --order learned --max-videos 2" \
  "plate_learned|--family plate --n 10 --order learned --max-videos 2" \
  "pen_learned|--family pen --n 10 --order learned --max-videos 1" \
  "rigid_isaac|--family flat --pool rigid_all --n 1 --order isaac --max-videos 2" \
  "rigid_learned|--family flat --pool rigid_all --n 1 --order learned --max-videos 2" |
xargs -P ${P:-2} -I{} bash -c 'name=${1%%|*}; args=${1#*|}; '"$PY"' isaac/run_e2e.py $args --seed0 930000 --out '"$OUT"'/$name --video '"$CL"'/${name}_{obj}_{t}_{seed}.mp4 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|rror:" >> '"$OUT"'/$name.log' _ {}

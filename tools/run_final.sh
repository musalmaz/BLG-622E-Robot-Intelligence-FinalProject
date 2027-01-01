#!/usr/bin/env bash
# Main test of the camera-only system (start tools/vision_server.py first), same fresh episodes in three arms, one placement per object:
# sim = simulator masks; none = cameras, skills blind to simulator truth; all four errors of isaac/real_noise.py = the same with errors.
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/final} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}; mkdir -p $OUT; S0=${SEED0:-994000}
job() { "$PY" isaac/run_e2e.py $2 --order learned --spread --f-table-max 120 --out "$OUT/$1" 2>&1 | grep --line-buffered -E "^\[e2e\]|^\[noise|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
ALL=calib,image,scene,sensor
{ for c in none ${ALL//,/+} sim; do case $c in sim) f="";; none) f="--vision --select rule --locate detector --blind";; *) f="--vision --select rule --locate detector --blind --noise $ALL";; esac
  echo "cloth_$c|--family cloth --n ${NC:-10} --seed0 $S0 $f"; echo "plate_$c|--family plate --n ${NL:-10} --seed0 $((S0 + 100)) $f"
  echo "pen_$c|--family pen --n ${NP:-20} --seed0 $((S0 + 200)) $f"
  i=3; for t in ${THICK:-2 5 10}; do echo "rigid${t}_$c|--family flat --pool rigid_all --n 1 --thickness $t --seed0 $((S0 + 100 * i)) $f"; i=$((i + 1)); done; done; } |
xargs -P ${P:-3} -d '\n' -n 1 bash -c 'job "${1%%|*}" "${1#*|}"' _
python3 tools/summarize_robust.py $OUT

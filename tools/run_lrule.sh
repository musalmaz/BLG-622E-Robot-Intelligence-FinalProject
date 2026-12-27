#!/usr/bin/env bash
# Learned edge skill L (learned) against the hand-written skills (isaac: C with rule monitor and recovery; plates: push_rim) and against FlatLab's push
# (flatlab: its 5 cm steps; flatlabfine: 8 mm steps), corrected physics: same episodes, one placement per object and thickness, same perception (simulator
# masks, SGBM), same limit on the robot-table force (120 N, that of the camera-only system).
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/lrule} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}; mkdir -p $OUT; S0=${SEED0:-992000}
job() { "$PY" $2 --out "$OUT/$1" 2>&1 | grep --line-buffered -E "^\[(e2e|flatlab)\]|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
E="isaac/run_e2e.py --spread --f-table-max 120"; F="isaac/run_flatlab_push.py --spread --f-table-max 120 --n 1"
{ for o in learned isaac; do echo "plate_$o|$E --family plate --n 10 --seed0 $((S0 + 600)) --order $o"; done
  i=0; for t in 2 3 5 7 10; do s=$((S0 + 100 * i))
    for o in learned isaac; do echo "rigid${t}_$o|$E --family flat --pool rigid_all --n 1 --thickness $t --seed0 $s --order $o"; done
    echo "rigid${t}_flatlab|$F --thickness $t --seed0 $s"; echo "rigid${t}_flatlabfine|$F --thickness $t --seed0 $s --step 0.008"; i=$((i + 1)); done; } |
xargs -P ${P:-4} -d '\n' -n 1 bash -c 'job "${1%%|*}" "${1#*|}"' _
python3 tools/summarize_lrule.py $OUT

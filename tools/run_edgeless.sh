#!/usr/bin/env bash
# Scenes without a usable near edge (isaac/edgeless.py), 4 scenes x 5 flat objects (5 mm), same objects and seeds as the open scene of tools/run_vla_pilot.sh.
#   tools/run_edgeless.sh ours     our system, unchanged: start ollama and tools/vision_server.py --locate-gpu first
#   tools/run_edgeless.sh edges    our system with the check of the near edge
#                                  (SCENES="wall open": only these; open = no change to the table)
#   tools/run_edgeless.sh pinch    the same with skill A forced
#   tools/run_edgeless.sh pi05     pi0.5-DROID: start tools/run_pi05_server.sh first
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/edgeless} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python} WRAP=${WRAP:-}; mkdir -p $OUT
export O="Book/Book1 Magazine/Magazine2 Disk/Disk4 Mouse_Pad/Mouse_Pad1 Box/Box1"
keep() { grep --line-buffered -E "^\[(e2e|vla)\]|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/"; }
ours() {
  $WRAP "$PY" isaac/run_e2e.py --family flat --pool rigid_all --thickness 5 --n 1 --seed0 1004300 --only $O --scene "${1/open/}" --command "pick up the {name}" --order learned \
    --spread --f-table-max 120 --vision --blind --video "$OUT/ours_$1_{obj}_{seed}.mp4" --max-videos 99 --out $OUT/ours_$1 < /dev/null 2>&1 | keep >> $OUT/ours_$1.log
}
edges() {        # our system with the check of the near edge (isaac/edges.py)
  $WRAP "$PY" isaac/run_e2e.py --family flat --pool rigid_all --thickness 5 --n 1 --seed0 1004300 --only $O --scene "${1/open/}" --command "pick up the {name}" --order learned \
    --spread --f-table-max 120 --vision --blind --video "$OUT/edges_$1_{obj}_{seed}.mp4" --max-videos 99 --out $OUT/edges_$1 < /dev/null 2>&1 | keep >> $OUT/edges_$1.log
}
pinch() {        # skill A (fingers on two opposite sides, from above) although its rule says 5 mm is too thin
  $WRAP "$PY" isaac/run_e2e.py --family flat --pool rigid_all --thickness 5 --n 1 --seed0 1004300 --only $O --scene "${1/open/}" --command "pick up the {name}" --order learned --force direct_pinch --pinch-h-min 0 \
    --spread --f-table-max 120 --vision --blind --video "$OUT/pinch_$1_{obj}_{seed}.mp4" --max-videos 99 --out $OUT/pinch_$1 < /dev/null 2>&1 | keep >> $OUT/pinch_$1.log
}
pi05() { $WRAP "$PY" isaac/run_vla.py --family flat --seed0 1004300 --objects $O --scene $1 --out $OUT/pi05_$1 < /dev/null 2>&1 | keep >> $OUT/pi05_$1.log; }
export -f ours edges pinch pi05 keep
printf '%s\n' ${SCENES:-wall closed far tray} | xargs -P 2 -I{} bash -c "$1 {}"
wc -l $OUT/$1_*.jsonl

#!/bin/bash
# Phase 9.8: end-to-end runs on fresh seeds (1100000+), SGBM perception, closed loop (rule monitor, re-measure / re-select / restart).
#   auto        the full system: perception -> applicability filter -> rule selector -> skill -> closed loop
#   edge_slide  the Phase 8 system (C only) on the same scenes and seeds: what the skill library adds
#   direct_pinch on the scenes the system refuses (coin, small card, drawer): is the refusal right (does a forced skill fail there)?
# -> results/faz9/e2e98/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/e2e98; log=$out/run.log; mkdir -p $out
N=${N:-20}
run() {
  for i in $(seq 1 60); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --perception sgbm --monitor rule --n $N --seed0 1100000 \
      --max-new 40 --out-dir $out "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
for sk in auto edge_slide; do
  run --scene flat_table --shapes box disk --thick 2 3 5 7 10 --skill $sk
  run --scene pen_table --shapes pen --thick 6 8 10 --skill $sk
  run --scene plate_table --shapes plate --thick 3 --skill $sk
  run --scene pen_holder --shapes pen --thick 8 10 --skill $sk
  run --scene card_drawer --shapes box --thick 2 3 5 --skill $sk
  run --scene coin_table --shapes disk --thick 2 3 --skill $sk
  run --scene small_card --shapes box --thick 2 3 --skill $sk
  run --scene short_card --shapes box --thick 2 3 --skill $sk
done
run --scene card_drawer --shapes box --thick 2 3 5 --skill direct_pinch
run --scene coin_table --shapes disk --thick 2 3 --skill direct_pinch
run --scene small_card --shapes box --thick 2 3 --skill direct_pinch
echo E2E_DONE >> $log

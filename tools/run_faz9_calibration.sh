#!/bin/bash
# Phase 9.3: h_min calibration. Skill A (direct pinch) forced on rods (pen shape) of decreasing diameter and on raised-rim plates; the
# simulator's object pose (sim features), no monitor / recovery. -> results/faz9/calib/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/calib; log=$out/run.log; mkdir -p $out
run() {
  for i in $(seq 1 40); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill direct_pinch --perception oracle --monitor none --no-recovery \
      --seed0 910000 --max-new 40 --out-dir $out "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
run --scene pen_table --shapes pen --thick 2 3 4 5 6 8 10 12 --n 20
run --scene plate_table --shapes plate --thick 3 --n 20
echo CALIB_DONE >> $log

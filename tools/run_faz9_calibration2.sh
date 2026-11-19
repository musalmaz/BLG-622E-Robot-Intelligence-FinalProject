#!/bin/bash
# Phase 9.3 calibration, part 2: skill A forced on (a) the Phase 8 flat objects (books 58-78 mm wide, disks 51-69 mm), (b) narrow plain
# strips 30 x 100 mm (width well inside the gripper: isolates the edge-height effect), (c) 1 mm rods, (d) plates (near-side rim point).
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/calib; log=$out/run2.log; mkdir -p $out
run() {
  for i in $(seq 1 60); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill direct_pinch --perception oracle --monitor none --no-recovery \
      --seed0 910000 --max-new 40 "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
rm -f $out/plate_table_direct_pinch_oracle.jsonl
run --out-dir $out --scene plate_table --shapes plate --thick 3 --n 20
run --out-dir $out --scene pen_table --shapes pen --thick 1 --n 20
run --out-dir $out --scene flat_table --shapes box disk --thick 1 2 3 5 10 --n 20
run --out-dir $out/strip --scene flat_table --shapes box --thick 1 2 3 5 --n 20 --set env.thin.object_style=plain "env.thin.box_half_xy=[0.015,0.05]"
echo CALIB2_DONE >> $log

#!/bin/bash
# Phase 9.3 calibration, part 3: 7 mm books/disks, 7 and 10 mm strips (between the 5 mm and 10 mm points of part 2).
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/calib; log=$out/run3.log; mkdir -p $out
run() {
  for i in $(seq 1 60); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill direct_pinch --perception oracle --monitor none --no-recovery \
      --seed0 910000 --max-new 40 "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
run --out-dir $out --scene flat_table --shapes box disk --thick 7 --n 20
run --out-dir $out/strip --scene flat_table --shapes box --thick 7 10 --n 20 --set env.thin.object_style=plain "env.thin.box_half_xy=[0.015,0.05]"
echo CALIB3_DONE >> $log

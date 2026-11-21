#!/bin/bash
# Phase 9.8: the full system with the length-dependent h_min of A (GripperSpec.h_min_short) on short flat objects, fresh seeds 1200000+
# (the thresholds were set from the 1100000+ forced runs). SGBM, closed loop. -> results/faz9/short_verify/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/short_verify; log=$out/run.log; mkdir -p $out
run() {
  for i in $(seq 1 20); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --perception sgbm --monitor rule --n 20 --seed0 1200000 \
      --max-new 40 --out-dir $out "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
run --scene coin_table --shapes disk --thick 2 3 --skill auto
run --scene small_card --shapes box --thick 2 3 --skill auto
run --scene short_card --shapes box --thick 2 3 --skill auto
echo VERIFY_DONE >> $log

#!/bin/bash
# Phase 9.4: axial extraction (B) on the pen holder scene (raised mount), fresh seeds 960000+ (the skill was tried on 900000-900003),
# simulator features and SGBM perception, auto selection. -> results/faz9/axial/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/axial; log=$out/run.log; mkdir -p $out
for src in ${SRCS:-oracle sgbm}; do
  for i in $(seq 1 20); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --scene pen_holder --skill auto --shapes pen --thick 8 10 \
      --n 20 --seed0 960000 --perception $src --monitor none --no-recovery --max-new 40 --out-dir $out >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
done
echo AX_DONE >> $log

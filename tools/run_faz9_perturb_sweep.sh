#!/bin/bash
# Phase 9.6: pick a first-attempt grasp error per scene that makes the open-loop skill fail often (no recovery, 10 seeds each).
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/perturb_sweep; log=$out/run.log; mkdir -p $out
run() { nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill auto --perception oracle --monitor none --no-recovery \
          --n 10 --seed0 980000 --max-new 200 --out-dir $out "$@" >> $log 2>&1; }
for d in 30 40 50; do run --scene pen_table --shapes pen --thick 8 --perturb-grasp $d; done
for z in 3 5; do run --scene plate_table --shapes plate --thick 3 --perturb-grasp-z $z; done
for d in 15 25; do run --scene plate_table --shapes plate --thick 3 --perturb-grasp $d; done
for d in 15 25 35; do run --scene pen_holder --shapes pen --thick 8 --perturb-grasp $d; done
echo SWEEP_DONE >> $log

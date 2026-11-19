#!/bin/bash
# Phase 9.2: end to end with perceived features (SGBM): probe -> fixed-priority selection -> skill. Pen / plate: A expected; holder / drawer:
# no registered skill applies yet (B, D come in 9.4 / 9.5) -> `infeasible` expected. -> results/faz9/e2e/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/e2e; log=$out/run.log; mkdir -p $out
run() {
  for i in $(seq 1 40); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --skill auto --perception sgbm --monitor rule \
      --seed0 930000 --max-new 30 --out-dir $out "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
run --scene pen_table --shapes pen --thick 6 8 10 --n 20
run --scene plate_table --shapes plate --thick 3 --n 20
run --scene card_drawer --shapes box --thick 2 3 5 --n 10
run --scene pen_holder --shapes pen --thick 8 10 --n 10
echo E2E_DONE >> $log

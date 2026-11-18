#!/bin/bash
# Faz 8: planner runs (rule, vlm) with the RULE monitor on stereo perception (ffs, sgbm); same grid/seeds as tools/run_faz8_stereo_full.sh.
# Separates the planner contribution from the learned monitor's false alarms. Waits for STEREO_DONE.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
while ! grep -q STEREO_DONE results/faz8/stereo/logs/progress.txt 2>/dev/null; do sleep 60; done
N=${N:-20}; mon=rule
for per in ffs sgbm; do
  for pl in rule vlm; do
    case $pl in rule) C="--cond rule";; vlm) C="--cond vlm";; esac
    for sc in empty basic surround broad; do
      name=${per}_${pl}_${mon}; out=results/faz8/stereo/$name/$sc; log=results/faz8/stereo/logs/${name}_$sc.log
      for i in $(seq 1 120); do
        nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py $C --perception $per --monitor $mon --scenario $sc --thick 2 5 10 --seed0 800000 --n $N --max-new 15 --out-dir $out >> $log 2>&1
        tail -n 3 $log | grep -q '^done' && break
      done
      echo "$name/$sc rows=$(cat $out/plan_*.jsonl 2>/dev/null | wc -l)" >> results/faz8/stereo/logs/progress.txt
    done
  done
done
echo STEREO_RULEMON_DONE >> results/faz8/stereo/logs/progress.txt

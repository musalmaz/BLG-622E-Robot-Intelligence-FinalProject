#!/bin/bash
# Faz 8: full system with two-camera (stereo) perception instead of noisy depth: FFS and SGBM, x planner {none (grip_20), rule, vlm}
# x monitor {learned, rule} on the DexDiff-like scenarios; 2/5/10 mm x {box, disk} x 20 episodes (seeds 800000-800019, paired with the
# noisy-depth runs). VLM = gemma3 on CPU (library mode). Results: results/faz8/stereo/<perception>_<planner>_<monitor>/<scenario>/.
# usage: tools/run_faz8_stereo_full.sh   (waits for the Broad re-run to finish)
cd "$(dirname "$0")/.."
export PYTHONPATH=.
while ! grep -q BROAD_RERUN_DONE results/faz8/dexdiff_logs/progress.txt 2>/dev/null; do sleep 60; done
N=${N:-20}
mkdir -p results/faz8/stereo/logs
for per in ffs sgbm; do
  for pl in grip rule vlm; do
    for mon in learned rule; do
      [ "$pl" != grip ] && [ "$mon" = rule ] && continue   # planner runs only with the learned monitor (full system); rule monitor only for the single strategy
      case $pl in grip) C="--cond fixed_grip --grip 20";; rule) C="--cond rule";; vlm) C="--cond vlm";; esac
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
done
echo STEREO_DONE >> results/faz8/stereo/logs/progress.txt

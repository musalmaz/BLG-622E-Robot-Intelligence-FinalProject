#!/bin/bash
# Phase 9.2: scene-feature perception vs the simulator on every skill scene, noisy depth and SGBM, 30 seeds per (scene, shape, thickness).
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/perception; mkdir -p $out
for src in sgbm noisy; do
  for i in $(seq 1 20); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python tools/eval_scene_features.py --source $src --n 30 --out $out >> $out/run_$src.log 2>&1
    tail -n 3 $out/run_$src.log | grep -q '^done' && break
  done
done
echo PERC_DONE >> $out/run_noisy.log

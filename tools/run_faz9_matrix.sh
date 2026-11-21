#!/bin/bash
# Phase 9.7: scene x skill matrix. Every executable skill forced on every scene (same seeds 1000000+), SGBM perception, closed loop on
# (rule monitor; a forced skill restarts itself, no re-selection). The selectors are then compared offline on this matrix
# (tools/faz9_selectors.py). One scene image per (scene, shape, thickness, seed) for the VLM selector. -> results/faz9/matrix/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/matrix; log=$out/run.log; mkdir -p $out
N=${N:-15}
run() {
  for i in $(seq 1 40); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --perception sgbm --monitor rule --n $N --seed0 1000000 \
      --max-new 40 --out-dir $out --save-images $out/images "$@" >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
}
for sk in edge_slide direct_pinch; do run --scene flat_table --shapes box disk --thick 2 5 7 10 --skill $sk; done
for sk in direct_pinch edge_slide; do run --scene pen_table --shapes pen --thick 8 --skill $sk; done
for sk in rim_lift direct_pinch edge_slide; do run --scene plate_table --shapes plate --thick 3 --skill $sk; done
for sk in axial_extract direct_pinch; do run --scene pen_holder --shapes pen --thick 8 --skill $sk; done
for sk in direct_pinch edge_slide; do run --scene card_drawer --shapes box --thick 3 --skill $sk; done
echo MATRIX_DONE >> $log

#!/bin/bash
# Phase 10: language-commanded scenes on fresh seeds (1300000+), SGBM, closed loop.
#   1. kitchen scenes (target + 3 coloured distractors): object perception, marked image, commands, full system run on the target
#   2. the same targets without distractors (base scenes, same seeds): does the clutter change the run on the target?
#   3. grounders offline: random, parser, gemma3 / qwen2.5vl (with and without the image), oracle
# -> results/faz10/
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz10; log=$out/run.log; mkdir -p $out
N=${N:-20}
loop() { for i in $(seq 1 40); do nice -n 10 conda run --no-capture-output -n robosuite_env python "$@" >> $log 2>&1; tail -n 3 $log | grep -q '^done' && break; done; }
loop eval_language.py --n $N --seed0 1300000 --max-new 30 --out-dir $out
for sc in "flat_table --shapes box --thick 3" "pen_table --shapes pen --thick 8" "coin_table --shapes disk --thick 2" \
          "small_card --shapes box --thick 3" "plate_table --shapes plate --thick 3"; do
  loop eval_skills.py --perception sgbm --monitor rule --n $N --seed0 1300000 --max-new 40 --out-dir $out/no_distractors --skill auto --scene $sc
done
echo SIM_DONE >> $log
nice -n 10 conda run --no-capture-output -n robosuite_env python tools/faz10_grounding.py --rows $out/kitchen_sgbm.jsonl \
  --vlm gemma3:latest qwen2.5vl:3b --text-only >> $out/grounding.log 2>&1
echo GROUNDING_DONE >> $log

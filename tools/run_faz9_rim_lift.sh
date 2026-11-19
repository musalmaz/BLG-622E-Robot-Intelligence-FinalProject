#!/bin/bash
# Phase 9: service plate (data/service_plate.jpg) picked up from below the rim (rim_lift). Validation on fresh seeds 950000+ (the skill was
# tuned on 940000-940005): simulator features and SGBM perception, auto selection; plus the plate perception check (new geometry).
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/rim_lift; log=$out/run.log; mkdir -p $out
for src in oracle sgbm; do
  for i in $(seq 1 20); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --scene plate_table --skill auto --shapes plate --thick 3 \
      --n 40 --seed0 950000 --perception $src --monitor none --no-recovery --max-new 40 --out-dir $out >> $log 2>&1
    tail -n 3 $log | grep -q '^done' && break
  done
done
rm -f results/faz9/perception/*.plate_old
for src in sgbm noisy; do
  python3 - "$src" <<'PY'
import json, sys
src = sys.argv[1]; p = f"results/faz9/perception/{src}.jsonl"
rows = [l for l in open(p) if json.loads(l)["scene"] != "plate_table"]
open(p, "w").writelines(rows)
PY
  nice -n 10 conda run --no-capture-output -n robosuite_env python tools/eval_scene_features.py --source $src --n 30 --scenes plate_table >> $log 2>&1
done
echo RIM_DONE >> $log

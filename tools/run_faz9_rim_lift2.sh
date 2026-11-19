#!/bin/bash
# Phase 9: rim lift, second pass after the plate classification fix (radial height profile): plate perception re-check (SGBM, noisy) and
# the SGBM end-to-end run on the same fresh seeds 950000+.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
out=results/faz9/rim_lift; log=$out/run2.log; mkdir -p $out
for src in sgbm noisy; do
  python3 - "$src" <<'PY'
import json, sys
p = f"results/faz9/perception/{sys.argv[1]}.jsonl"
rows = [l for l in open(p) if json.loads(l)["scene"] != "plate_table"]
open(p, "w").writelines(rows)
PY
  nice -n 10 conda run --no-capture-output -n robosuite_env python tools/eval_scene_features.py --source $src --n 30 --scenes plate_table >> $log 2>&1
done
rm -f $out/plate_table_auto_sgbm.jsonl
for i in $(seq 1 20); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_skills.py --scene plate_table --skill auto --shapes plate --thick 3 \
    --n 40 --seed0 950000 --perception sgbm --monitor none --no-recovery --max-new 40 --out-dir $out >> $log 2>&1
  tail -n 3 $log | grep -q '^done' && break
done
echo RIM2_DONE >> $log

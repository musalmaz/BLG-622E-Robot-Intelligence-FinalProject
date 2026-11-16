#!/bin/bash
# Faz 7b: feedback modu (overhang_grip = 20 mm) TAM SISTEMDE (gurultulu derinlik + ogrenilmis izleyici + kapali cevrim); ayni tohumlar/hucreler (600000+, 100 bolum)
# karsilastirma: results/faz7/plan_{rule,fixed_frac_f0.5,...}.jsonl. Devam edilebilir.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
for i in $(seq 1 40); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond fixed_grip --grip 20 --n 10 --max-new 25 >> results/faz7/logs/plan_fixed_grip_g20.log 2>&1
  tail -n 3 results/faz7/logs/plan_fixed_grip_g20.log | grep -q '^done' && break
done
wc -l results/faz7/plan_fixed_grip_g20.jsonl > results/faz7/finished_faz7b_fullsystem.txt

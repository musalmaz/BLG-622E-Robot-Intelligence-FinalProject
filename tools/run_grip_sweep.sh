#!/bin/bash
# Faz 7b: geri besleme modu (hedef = min(kavrama tasmasi, agirlik merkezi siniri)) taramasi. Oracle: gorulen/gorulmeyen boyut; gurultulu algi: frac ile ayni kosul.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
run() {  # out-name, args...
  out=$1; shift
  for i in $(seq 1 80); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_strategies.py "$@" --out results/faz7/$out.jsonl --max-new 40 >> results/faz7/logs/$out.log 2>&1
    tail -n 3 results/faz7/logs/$out.log | grep -q '^done' && break
  done
}
run grip_seen   --grips 8 10 12 14 16 20 --n 15 --thick 2 5 10
run grip_unseen --grips 8 10 12 14 16 20 --n 15 --thick 2 5 10 --scale 1.2 1.35
run noisy_grip_seen --grips 10 14 20 --n 15 --thick 2 3 5 10 --perception noisy_depth
run noisy_frac_seen --fracs 0.4 0.5 0.6 --n 15 --thick 2 3 5 10 --perception noisy_depth
date > results/faz7/finished_grip.txt

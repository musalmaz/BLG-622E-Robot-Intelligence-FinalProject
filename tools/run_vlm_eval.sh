#!/bin/bash
# Faz 7: VLM kosullari (Ollama, CPU). Arguman: "<cond>:<model>" ciftleri, orn. vlm:gemma3:latest vlm_noimg:gemma3:latest
# Planlayici eval'i bitmeden baslatma (GL cakismasi): once finished_planner.txt beklenir.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
until [ -f results/faz7/finished_planner.txt ]; do sleep 30; done
for spec in "$@"; do
  cond=${spec%%:*}; model=${spec#*:}; tag=${model//[:\/]/-}
  for i in $(seq 1 60); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond $cond --model $model --n 10 --max-new 25 >> results/faz7/logs/plan_${cond}_${tag}.log 2>&1
    tail -n 3 results/faz7/logs/plan_${cond}_${tag}.log | grep -q '^done' && break
  done
done
date > results/faz7/finished_vlm.txt

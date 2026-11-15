#!/bin/bash
# Faz 7 (surekli mod): fixed_frac(0.5), rule_frac (200'er bolum) ve VLM frac kosullari (100'er). frac taramasi (GPU) bitince baslar. Devam edilebilir.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
until [ -f results/faz7/finished_frac.txt ]; do sleep 30; done
run() {  # cond model n
  tag=$1; [ -n "$2" ] && tag=${1}_${2//[:\/]/-}
  for i in $(seq 1 80); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond $1 ${2:+--model $2} --n $3 --max-new 25 >> results/faz7/logs/plan_$tag.log 2>&1
    tail -n 3 results/faz7/logs/plan_$tag.log | grep -q '^done' && break
  done
}
run fixed_frac "" 20
run rule_frac "" 20
run vlm_frac gemma3:latest 10
run vlm_frac qwen2.5vl:3b 10
run vlm_frac_noimg gemma3:latest 10
date > results/faz7/finished_fraccond.txt

#!/bin/bash
# Faz 7: planlayici karsilastirmasinin thin_threshold=2.5 mm ile yeniden kosusu (eski sonuclar results/faz7/old_thr35). Hepsi 10 tohum/hucre (=100 bolum).
# VLM yanitlari onbellekte (ayni sahne -> ayni yanit), bu yuzden hizli. Devam edilebilir; iki render sureci ayni anda calistirilmaz.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
run() {  # cond model
  tag=$1; [ -n "$2" ] && tag=${1}_${2//[:\/]/-}
  for i in $(seq 1 80); do
    nice -n 10 conda run --no-capture-output -n robosuite_env python eval_planner.py --cond $1 ${2:+--model $2} --n 10 --max-new 25 >> results/faz7/logs/rerun_$tag.log 2>&1
    tail -n 3 results/faz7/logs/rerun_$tag.log | grep -q '^done' && break
  done
}
for c in fixed_shallow rule best fixed_frac rule_frac; do run $c ""; done
run vlm gemma3:latest; run vlm qwen2.5vl:3b; run vlm_noimg gemma3:latest
run vlm_frac gemma3:latest; run vlm_frac qwen2.5vl:3b; run vlm_frac_noimg gemma3:latest
date > results/faz7/finished_rerun.txt

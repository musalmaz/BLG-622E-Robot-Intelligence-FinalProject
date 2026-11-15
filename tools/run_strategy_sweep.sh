#!/bin/bash
# Faz 7: strateji taramasi (oracle). Bellek sizintisi icin surec 40 bolumde cikar, burada yeniden baslatilir. Devam edilebilir.
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/faz7/logs
for i in $(seq 1 60); do
  nice -n 10 conda run --no-capture-output -n robosuite_env python eval_strategies.py --max-new 40 >> results/faz7/logs/strategies.log 2>&1
  if tail -n 3 results/faz7/logs/strategies.log | grep -q '^done'; then date > results/faz7/finished_strategies.txt; break; fi
done

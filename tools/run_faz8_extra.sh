#!/bin/bash
# Faz 8 re-runs/extras queued after the generalisation runs: planner_nogeom (fixed bug), oracle perception with rule / no monitor.
cd "$(dirname "$0")/.."
while pgrep -f "run_faz8_generalization.sh|run_faz8_ablations.sh" > /dev/null; do sleep 60; done
tools/run_faz8_ablations.sh planner_nogeom oracle_monrule oracle_monnone
echo EXTRA_DONE >> results/faz8/logs/progress.txt

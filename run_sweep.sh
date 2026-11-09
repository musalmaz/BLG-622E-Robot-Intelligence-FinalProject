#!/bin/bash
# overhang_min x overhang_frac taramasi (adaptive), disk 2 mm ve kutu 10 mm ayri ayri
# kullanim: ./run_sweep.sh <seed0> <n> <etiket>
S0=${1:-0}; N=${2:-100}; TAG=${3:-sweep}
mkdir -p results/sweep /tmp/sweep
for shape_th in "disk 2" "box 10"; do
  set -- $shape_th; sh=$1; th=$2
  for mn in 0.010 0.012 0.014; do for fr in 0.4 0.6 0.8; do
    echo "$sh $th $mn $fr"
  done; done
done | xargs -P 4 -L 1 bash -c 'python run_oracle.py --shape $0 --thickness $1 --n '$N' --seed0 '$S0' --out results/sweep/'$TAG'_$0$1_min$2_frac$3.json control.overhang_mode=adaptive control.overhang_min=$2 control.overhang_frac=$3 > /tmp/sweep/'$TAG'_$0$1_min$2_frac$3.log 2>&1'

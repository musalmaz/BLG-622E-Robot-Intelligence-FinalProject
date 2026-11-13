#!/bin/bash
# Perception accuracy (RQ1) in the FlatLab scene: noisy_depth, SGBM, SGBM + RGB mask, FFS (sequential, one FFS process at a time).
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/flatlab
rm -f results/flatlab/finished_perception.txt
python eval_perception.py --n 20 --source noisy              --out results/flatlab/acc_noisy.json      > results/flatlab/acc_noisy.log 2>&1
python eval_perception.py --n 20 --source sgbm               --out results/flatlab/acc_sgbm.json       > results/flatlab/acc_sgbm.log 2>&1
python eval_perception.py --n 20 --source sgbm --mask rgb    --out results/flatlab/acc_sgbm_rgb.json   > results/flatlab/acc_sgbm_rgb.log 2>&1
python eval_perception.py --n 20 --source ffs                --out results/flatlab/acc_ffs.json        > results/flatlab/acc_ffs.log 2>&1
date > results/flatlab/finished_perception.txt

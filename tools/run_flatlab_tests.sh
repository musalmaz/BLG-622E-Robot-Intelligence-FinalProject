#!/bin/bash
# Re-run the Phase 2/3 success-rate tests in the FlatLab scene (book object + wood table; now the default).
# usage: tools/run_flatlab_tests.sh [oracle] [noisy] [sgbm] [ffs] [rgbseg]  (ffs is not in the default set: run it alone, one FFS process at a time)   (default: all; sequential because of 4 GB VRAM)
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/flatlab
rm -f results/flatlab/finished.txt
RUNS=${@:-oracle noisy sgbm}
for r in $RUNS; do
  case $r in
    oracle) OV="" ;;
    noisy)  OV="ablation.perception=noisy_depth" ;;
    sgbm)   OV="ablation.perception=stereo perception.stereo_method=sgbm" ;;
    rgbseg) OV="ablation.perception=stereo perception.stereo_method=sgbm perception.mask_source=rgb" ;;
    ffs)    OV="ablation.perception=stereo perception.stereo_method=ffs" ;;
  esac
  # options first, then all positional overrides (argparse nargs='*' cannot be split)
  python run_oracle.py --n 20 --out results/flatlab/${r}_n20.json control.overhang_mode=adaptive $OV > results/flatlab/${r}_n20.log 2>&1
done
date > results/flatlab/finished.txt

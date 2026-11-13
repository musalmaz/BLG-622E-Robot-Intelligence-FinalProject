#!/bin/bash
# Closed-loop control with the RGB (U-Net) mask vs the simulator mask, per asset pool. SGBM stereo, box objects, 2/5/10 mm, 20 seeds.
# The U-Net (data/seg_pools/segnet.pt) never saw the held-out pools (unseen_instance, unseen_class).
# Output: results/flatlab/unseen_<pool>_<mask>.{json,log}, results/flatlab/finished_unseen.txt
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/flatlab
rm -f results/flatlab/finished_unseen.txt
POOLS=${@:-seen unseen_instance unseen_class}
for pool in $POOLS; do
  OVP=$(python -c "from thinobj.env.pools import override; print(' '.join('\"%s\"' % o for o in override('$pool')))")
  for mask in sim rgb; do
    eval python run_oracle.py --shape box --n 20 --out results/flatlab/unseen_${pool}_${mask}.json \
      control.overhang_mode=adaptive ablation.perception=stereo perception.stereo_method=sgbm perception.mask_source=$mask \
      perception.seg_weights=data/seg_pools/segnet.pt $OVP > results/flatlab/unseen_${pool}_${mask}.log 2>&1
  done
done
date > results/flatlab/finished_unseen.txt

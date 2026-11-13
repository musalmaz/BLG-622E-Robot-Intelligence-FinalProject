#!/bin/bash
# Re-collect RGB-segmentation data in the FlatLab scene and retrain the U-Net.
# Output goes to data/seg_flatlab (the old data/seg is kept as a backup). Writes data/seg_flatlab/finished.txt at the end.
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
OUT=data/seg_flatlab
mkdir -p $OUT
rm -f $OUT/finished.txt
# train: 3 parallel processes x 2 configs each (configs 0..5 = (box,disk) x (2,5,10 mm))
python collect_seg_data.py --split train --configs 0 1 --out $OUT > $OUT/collect_train_a.log 2>&1 &
python collect_seg_data.py --split train --configs 2 3 --out $OUT > $OUT/collect_train_b.log 2>&1 &
python collect_seg_data.py --split train --configs 4 5 --out $OUT > $OUT/collect_train_c.log 2>&1 &
wait
python collect_seg_data.py --split val  --out $OUT > $OUT/collect_val.log 2>&1 &
python collect_seg_data.py --split test --out $OUT > $OUT/collect_test.log 2>&1 &
wait
python train_seg.py --data $OUT --out $OUT/segnet.pt --epochs 25 > $OUT/train.log 2>&1
python eval_seg.py --data $OUT > $OUT/eval.log 2>&1
date > $OUT/finished.txt

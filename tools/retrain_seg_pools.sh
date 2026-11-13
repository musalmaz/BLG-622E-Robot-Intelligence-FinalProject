#!/bin/bash
# U-Net generalisation experiment in the FlatLab scene.
#   train/val/test : SEEN assets (Book1-4, Magazine1-5, Photo_Album1-3) + disks
#   utest_inst     : held-out instances (Book5, Magazine6, Photo_Album4)       [box configs only]
#   utest_cls      : held-out classes (Painting1-4, Cutting_Board1-6)           [box configs only]
# Output: data/seg_pools (data/seg_flatlab is kept). Writes data/seg_pools/finished.txt at the end.
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
OUT=data/seg_pools
mkdir -p $OUT
rm -f $OUT/finished.txt
python collect_seg_data.py --split train --configs 0 1 --out $OUT > $OUT/collect_train_a.log 2>&1 &
python collect_seg_data.py --split train --configs 2 3 --out $OUT > $OUT/collect_train_b.log 2>&1 &
python collect_seg_data.py --split train --configs 4 5 --out $OUT > $OUT/collect_train_c.log 2>&1 &
wait
python collect_seg_data.py --split val  --out $OUT > $OUT/collect_val.log 2>&1 &
python collect_seg_data.py --split test --out $OUT > $OUT/collect_test.log 2>&1 &
python collect_seg_data.py --split utest_inst --configs 0 1 2 --out $OUT > $OUT/collect_utest_inst.log 2>&1 &
wait
python collect_seg_data.py --split utest_cls --configs 0 1 2 --out $OUT > $OUT/collect_utest_cls.log 2>&1
python train_seg.py --data $OUT --out $OUT/segnet.pt --epochs 25 > $OUT/train.log 2>&1
for pre in test utest_inst utest_cls; do
  python eval_seg.py --data $OUT --prefix $pre > $OUT/eval_$pre.log 2>&1
done
date > $OUT/finished.txt

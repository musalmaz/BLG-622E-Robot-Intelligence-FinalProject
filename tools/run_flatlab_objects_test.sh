#!/bin/bash
# Oracle success per FlatLab object class (box-shaped meshes; 2/5/10 mm; 20 seeds each; adaptive overhang).
# usage: tools/run_flatlab_objects_test.sh   -> results/flatlab/objects_<class>.{json,log}, results/flatlab/finished_objects.txt
set -u
source "$(conda info --base 2>/dev/null || echo ~/miniconda3)/etc/profile.d/conda.sh"
conda activate robosuite_env
cd "$(dirname "$0")/.."
export PYTHONPATH=.
mkdir -p results/flatlab
rm -f results/flatlab/finished_objects.txt
declare -A POOL
POOL[Book]="Book1,Book2,Book3,Book4,Book5"
POOL[Magazine]="Magazine/Magazine1,Magazine/Magazine2,Magazine/Magazine3,Magazine/Magazine4,Magazine/Magazine5,Magazine/Magazine6"
POOL[Photo_Album]="Photo_Album/Photo_Album1,Photo_Album/Photo_Album2,Photo_Album/Photo_Album3,Photo_Album/Photo_Album4"
POOL[Painting]="Painting/Painting1,Painting/Painting2,Painting/Painting3,Painting/Painting4"
POOL[Cutting_Board]="Cutting_Board/Cutting_Board1,Cutting_Board/Cutting_Board2,Cutting_Board/Cutting_Board3,Cutting_Board/Cutting_Board4,Cutting_Board/Cutting_Board5,Cutting_Board/Cutting_Board6"
for c in Book Magazine Photo_Album Painting Cutting_Board; do
  python run_oracle.py --shape box --n 20 --out results/flatlab/objects_$c.json control.overhang_mode=adaptive \
      env.thin.object_style=flatlab "env.thin.object_pool=[${POOL[$c]}]" > results/flatlab/objects_$c.log 2>&1
done
date > results/flatlab/finished_objects.txt

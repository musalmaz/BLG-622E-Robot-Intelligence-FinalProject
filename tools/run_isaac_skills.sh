#!/usr/bin/env bash
# Isaac skill tests (Phase 9 skills on FlatLab objects): 3 conditions x 50 episodes per skill.
# direct_pinch: 5 objects x 2 thicknesses {10,12 mm} x n=5 seeds; rim_lift: 5 plates x n=10 seeds.
# push_rim: 5 plates x n=10 seeds (pushed over the edge first); cloth_pinch: 5 FlatLab cloths x n=10 seeds (GPU deformables); axial_extract: 5 SimReady pens in a SimReady mug x n=10 seeds. SKILLS="direct_pinch rim_lift push_rim" selects skills; resumable (run_skills.py skips finished episodes).
cd "$(dirname "$0")/.."
OUT=${OUT:-results/isaac/skills}; CL=${CL:-results/isaac/clips/skills}; mkdir -p $OUT $CL
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
for sk in ${SKILLS:-direct_pinch rim_lift}; do
  for c in ${CONDS:-nominal perturb_open perturb_loop}; do
    if [ $sk = direct_pinch ]; then echo "$sk $c --thickness 10 12 --n 5"; else echo "$sk $c --n 10"; fi
  done
done | xargs -P ${P:-3} -L 1 bash -c 'sk=$0; c=$1; shift; '"$PY"' isaac/run_skills.py --skill $sk --cond $c "$@" --out '"$OUT"'/${sk}_$c --video '"$CL"'/${sk}_${c}_{obj}_{t}_{seed}.mp4 --max-videos 2 2>&1 | grep --line-buffered -E "^\[sk\]|Traceback|rror:" >> '"$OUT"'/${sk}_$c.log'

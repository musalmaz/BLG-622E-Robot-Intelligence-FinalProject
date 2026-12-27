#!/usr/bin/env bash
# Skill B with the reachable hand pitch (skill_pen._reachable_frame) against the fixed 30 deg pitch, paired. Needs ~3 GB GPU per process.
#   tools/run_pen_fix.sh video   the seeds with failures in e2e v3, both versions, with clips -> results/isaac/clips/pen_fix
#   tools/run_pen_fix.sh test    fresh seeds 960000+ (50 episodes per version)
cd "$(dirname "$0")/.."
OUT=results/isaac/pen_fix; CL=results/isaac/clips/pen_fix; mkdir -p $OUT $CL
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
if [ "$1" = video ]; then J=$(for s in 930000 930001 930002 930005 930007; do for v in old new; do echo "$v $s 1 5"; done; done)
else J=$(for v in old new; do echo "$v 960000 10 0"; done); fi
echo "$J" | xargs -P "${P:-3}" -L 1 bash -c '[ "$0" = old ] && export PEN_FIXED_PITCH=1
  '"$PY"' isaac/run_e2e.py --family pen --order learned --seed0 $1 --n $2 --max-videos $3 --out '$OUT'/${0}_$1 \
    --video "'$CL'/${0}_{obj}_{seed}.mp4" 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|rror:" >> '$OUT'/${0}_$1.log'
grep -h SUMMARY $OUT/*.log

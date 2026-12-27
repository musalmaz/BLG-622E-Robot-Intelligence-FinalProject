#!/usr/bin/env bash
# Paired test of the per-round force-aware push selection of L (learn_policy.ForceAware, CONDS=round: RoundQ, clear: RoundQ + hand out of view while measuring): same model and episodes with and without it.
#   tools/run_force_eval.sh <out dir> <seed0> <n per pool x thickness> <pool> <thickness...>
# One shard (own output directory) per condition and thickness, JOBS at a time.
cd "$(dirname "$0")/.."
out=$1; seed0=$2; n=$3; pool=$4; shift 4
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}; mkdir -p "$out"
export RGB PY out seed0 n pool Q=${Q:-data/learn/l3.pt} LAM=${LAM:-1}
for t in "$@"; do for c in ${CONDS:-base force}; do echo "$c $t"; done; done | xargs -P "${JOBS:-3}" -L 1 bash -c '
  d=$out/${0}_${pool}_$1; f=(); [ "$0" = force ] && f=(--force data/learn/force.pt --lam $LAM)
  [ "$0" = round ] && f=(--round-q data/learn/round.pt)
  [ "$0" = numeric ] && f=(--round-q data/learn/round.pt --alarm numeric)
  [ "$0" = vlm ] && f=(--round-q data/learn/round.pt --alarm vlm)
  [ "$0" = clear ] && f=(--round-q data/learn/round.pt --clear)
  $PY isaac/collect_learn.py --match $pool --thick-list $1 --n $n --seed0 $seed0 --policy $Q ${RGB:+--save-rgb} "${f[@]}" --out $d 2>&1 \
    | grep --line-buffered -E "^\[learn\]|Traceback|rror:" >> $d.log'

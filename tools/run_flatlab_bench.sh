#!/usr/bin/env bash
# FlatLab's protocol (5 trials per object) on its objects that none of our tests used (isaac/flatlab_bench.py): camera-only system, unchanged.
# Start tools/vision_server.py first. Two simulations at a time: three with these cloths ran out of the 16 GB GPU memory.
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/flatlab_bench} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}; mkdir -p $OUT; S0=${SEED0:-997000}
ARM=${ARM---vision --select rule --locate detector --blind}; TAG=${TAG:-camera}
job() { "$PY" isaac/run_e2e.py --family flatlab --order learned --spread --n 5 --f-table-max 120 $2 --out "$OUT/$1" < /dev/null 2>&1 | grep --line-buffered -E "^\[e2e\]|^\[noise|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
printf '%s\n' "sheets_$TAG|$ARM --seed0 $S0 --objects Scarf/Scarf2 Scarf/Scarf3 Scarf/Scarf4 Towel/Towel1 Towel/Towel2 Towel/Towel3 Towel/Towel4" \
  "garments_$TAG|$ARM --seed0 $((S0 + 100)) --objects Shorts/Shorts1 Shorts/Shorts2 Shorts/Shorts3 Shorts/Shorts4 Skirt/Skirt1 Skirt/Skirt2 Skirt/Skirt3 Skirt/Skirt4" |
xargs -P 2 -d '\n' -n 1 bash -c 'job "${1%%|*}" "${1#*|}"' _
wc -l $OUT/*.jsonl

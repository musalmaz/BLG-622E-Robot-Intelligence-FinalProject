#!/usr/bin/env bash
# Object found by the detector or by a VLM (tools/vlm_locate.py): same fresh placements of the long scarves and towels, camera-only system.
# Start tools/vision_server.py and ollama (qwen3-vl:4b) first. The VLM runs on the CPU: no room on the GPU beside two simulations.
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/vlm_locate} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}; mkdir -p $OUT; S0=${SEED0:-998000}
job() { "$PY" isaac/run_e2e.py --family flatlab --order learned --spread --n ${N:-5} --f-table-max 120 --vision --select rule --locate detector --blind $2 --out "$OUT/$1" < /dev/null 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
O="--seed0 $S0 --objects Scarf/Scarf2 Scarf/Scarf3 Scarf/Scarf4 Towel/Towel1 Towel/Towel2 Towel/Towel3 Towel/Towel4"
printf '%s\n' "detector|$O" "vlm|--locate vlm $O" | xargs -P 2 -d '\n' -n 1 bash -c 'job "${1%%|*}" "${1#*|}"' _
wc -l $OUT/*.jsonl

#!/usr/bin/env bash
# Does the VLM as object finder (--locate vlm) harm the scenes the detector already solves? Both arms on the same fresh episodes, camera-only system.
# Start ollama (qwen3-vl:4b) and tools/vision_server.py --locate-gpu first (small scenes: the VLM fits on the GPU beside two simulations).
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/vlm_regress} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}; mkdir -p $OUT; S0=${SEED0:-1001000}
job() { "$PY" isaac/run_e2e.py $2 --order learned --spread --f-table-max 120 --vision --select rule --blind --out "$OUT/$1" < /dev/null 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
for c in detector vlm; do [ $c = vlm ] && f="--locate vlm" || f="--locate detector"
  echo "cloth_$c|--family cloth --n 5 --seed0 $S0 $f"; echo "plate_$c|--family plate --n 5 --seed0 $((S0 + 100)) $f"
  echo "pen_$c|--family pen --n 4 --seed0 $((S0 + 200)) $f"; echo "flat_$c|--family flat --pool rigid_all --n 1 --thickness 5 --seed0 $((S0 + 300)) $f"
done | xargs -P 2 -d '\n' -n 1 bash -c 'job "${1%%|*}" "${1#*|}"' _
wc -l $OUT/*.jsonl

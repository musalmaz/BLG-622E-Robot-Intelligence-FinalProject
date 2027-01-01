#!/usr/bin/env bash
# Camera-only system end to end, same fresh episodes in two arms: old = detector + rule (the system until 2026), new = the VLM finds the object and
# chooses the skill (defaults). Start ollama (qwen3-vl:4b) and tools/vision_server.py --locate-gpu first. Large cloths one simulation at a time (GPU memory).
# Resumable. WRAP: a program in front of Python (driver libraries). Summary: tools/summarize_vlm_system.py
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/vlm_system} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python} WRAP=${WRAP:-}; mkdir -p $OUT; S0=${SEED0:-1004000}
job() { $WRAP "$PY" isaac/run_e2e.py $2 --order learned --spread --f-table-max 120 --vision --blind --out "$OUT/$1" < /dev/null 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
arms() { echo "$1_old|$2 --select rule --locate detector"; echo "$1_new|$2 --select vlm --locate scene"; }
run() { xargs -P $1 -d '\n' -n 1 bash -c 'job "${1%%|*}" "${1#*|}"' _; }
{ arms plate "--family plate --n 3 --seed0 $((S0 + 100))"; arms pen "--family pen --n 4 --seed0 $((S0 + 200))"
  arms cloth "--family cloth --n 3 --seed0 $S0"; arms flat "--family flat --pool rigid_all --n 1 --thickness 5 --seed0 $((S0 + 300))"; } | run 2
arms big "--family flatlab --n 2 --seed0 $((S0 + 500))" | run ${PBIG:-1}
wc -l $OUT/*.jsonl

#!/usr/bin/env bash
# Our system (camera only, VLM) with the language commands that pi0.5-DROID got in tools/run_vla_pilot.sh: same 20 episodes, same commands; the pen
# episodes also with the second pen command. Start ollama (qwen3-vl:4b) and tools/vision_server.py --locate-gpu first. Resumable.
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/pi05/ours} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python} WRAP=${WRAP:-}; mkdir -p $OUT
job() {
  IFS='|' read -r name family seed command extra <<< "$1"
  $WRAP "$PY" isaac/run_e2e.py --family $family --seed0 $seed --n 1 --command "$command" $extra --order learned --spread --f-table-max 120 --vision --blind \
    --video "$OUT/${name}_{obj}_{seed}.mp4" --max-videos 99 --out "$OUT/$name" < /dev/null 2>&1 |
    grep --line-buffered -E "^\[e2e\]|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$name.log"
}
export -f job
printf '%s\n' "pen|pen|1004200|take the pen out of the mug|" "pen_hold|pen|1004200|pick up the pen and hold it in the air|" \
  "plate|plate|1004100|pick up the {name}|" "cloth|cloth|1004000|pick up the {name}|" \
  "flat|flat|1004300|pick up the {name}|--pool rigid_all --thickness 5 --only Book/Book1 Magazine/Magazine2 Disk/Disk4 Mouse_Pad/Mouse_Pad1 Box/Box1" |
  xargs -P 2 -d '\n' -n 1 bash -c 'job "$1"' _
wc -l $OUT/*.jsonl

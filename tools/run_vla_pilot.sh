#!/usr/bin/env bash
# pi0.5-DROID on 20 episodes of the end-to-end test results/isaac/vlm_system (same objects and seeds). Start tools/run_pi05_server.sh first.
# Two simulations at a time (GPU memory with the policy server: 14.6 of 16 GB). Resumable.
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/pi05/pilot} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python} WRAP=${WRAP:-}; mkdir -p $OUT
job() { $WRAP "$PY" isaac/run_vla.py --family $1 --seed0 $2 $3 --out "$OUT/$1" < /dev/null 2>&1 | grep --line-buffered -E "^\[vla\]|Traceback|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
printf '%s\n' "plate|1004100|" "pen|1004200|" "cloth|1004000|" "flat|1004300|--objects Book/Book1 Magazine/Magazine2 Disk/Disk4 Mouse_Pad/Mouse_Pad1 Box/Box1" |
  xargs -P 2 -d '\n' -n 1 bash -c 'IFS="|" read -r f s x <<< "$1"; job "$f" "$s" "$x"' _
wc -l $OUT/*.jsonl

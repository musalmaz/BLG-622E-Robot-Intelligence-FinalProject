#!/usr/bin/env bash
# SimReady plates (foot ring, real lip gap). rim_*: the rim lift on the two plates deep enough for the lower finger, simulator perception, 70 N,
# 3 conditions x 50 episodes; rim_nominal_sgbm: with the camera's measurement; system: the camera-only system (needs tools/vision_server.py) on all six.
# First probe (results/isaac/sr_plates, seeds 995000+): 20 N 8/12, 70 N 12/12.
cd "$(dirname "$0")/.."
export OUT=${OUT:-results/isaac/sr_plates/test} PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}; mkdir -p $OUT; S0=${SEED0:-996000}
job() { "$PY" $2 --out "$OUT/$1" 2>&1 | grep --line-buffered -E "^\[(sk|e2e)\]|Traceback|Timeout|[a-zA-Z]Error:|File .*isaac/" >> "$OUT/$1.log"; }
export -f job
D="SR/dishware_plate_a02 SR/dishware_plate_a03"; ALL="$D SR/dishware_plate_a01 SR/dishware_plate_medium_b01 SR/dishware_plate_small_b01 SR/dishware_teaset_plate_ceramic_old_a01"
R="isaac/run_skills.py --skill rim_lift --seed0 $S0 --set grip_force=70 f_table_max=120"
{ echo "system|isaac/run_e2e.py --family plate --order learned --vision --select rule --locate detector --blind --spread --n ${NE:-10} --seed0 $((S0 + 100)) --f-table-max 120 --objects $ALL"
  for c in perturb_loop perturb_open nominal; do echo "rim_$c|$R --cond $c --perception oracle --n ${N:-25} --objects $D"; done
  echo "rim_nominal_sgbm|$R --perception sgbm --n ${NS:-10} --objects $D"; } |
xargs -P 3 -d '\n' -n 1 bash -c 'job "${1%%|*}" "${1#*|}"' _
for f in $OUT/*.jsonl; do python3 - $f <<'P'
import collections, json, sys
R = [json.loads(l) for l in open(sys.argv[1])]
print(sys.argv[1].split("/")[-1], sum(r["success"] for r in R), "/", len(R), dict(collections.Counter((r["asset"].split("_", 1)[1], r["result"]) for r in R)))
P
done

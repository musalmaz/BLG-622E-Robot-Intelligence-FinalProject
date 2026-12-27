#!/usr/bin/env bash
# E2E fourth round: v3 (tools/run_e2e_v3.sh) with the push parameters of L re-chosen every round (run_e2e.py --round-q, learn_policy.RoundQ), same
# episodes. Pen and cloth do not use L and are not re-run. One shard per thickness, P at a time; the shards are joined at the end.
cd "$(dirname "$0")/.."
OUT=results/isaac/e2e_v4; mkdir -p $OUT/shards
PY=${PY:-$HOME/musa_work/isaacsim_env/bin/python}
{ echo "plate_learned|--family plate --n 10"
  for t in 2 5 7 10 12; do echo "rigid_learned_$t|--family flat --pool rigid_all --n 1 --thickness $t"; done
  for t in 2 5 7 10 12; do echo "flat_learned_$t|--family flat --n 5 --thickness $t"; done; } |
xargs -P ${P:-4} -I{} bash -c 'name=${1%%|*}; args=${1#*|}; '"$PY"' isaac/run_e2e.py $args --order learned --round-q data/learn/round.pt --seed0 930000 --out '"$OUT"'/shards/$name 2>&1 | grep --line-buffered -E "^\[e2e\]|Traceback|rror:" >> '"$OUT"'/shards/$name.log' _ {}
for f in plate flat rigid; do cat $OUT/shards/${f}_learned*.jsonl > $OUT/${f}_learned.jsonl; done
python3 - <<'P'
import collections, json, sys
sys.path.insert(0, "tools")
sys.argv = ["x", "results/isaac/none"]
import contextlib, io
with contextlib.redirect_stdout(io.StringIO()):
    from summarize_e2e import mcnemar, pct
def load(v, f):
    return {(r["asset"], r["thickness_mm"], r["seed"]): r for r in map(json.loads, open(f"results/isaac/{v}/{f}_learned.jsonl"))}
O, N = {}, {}
for f in ("flat", "plate", "rigid"):
    a, b = load("e2e_v3", f), load("e2e_v4", f)
    O.update({(f, *k): r for k, r in a.items()}), N.update({(f, *k): r for k, r in b.items()})
    for nm, x in (("v3", a), ("v4", b)):
        print(f, nm, pct(sum(r["success"] for r in x.values()), len(x)), collections.Counter(r["result"] for r in x.values() if not r["success"]).most_common())
    print("  paired n, only v4, only v3, p:", mcnemar(b, a))
print("all: paired n, only v4, only v3, p:", mcnemar(N, O))
P

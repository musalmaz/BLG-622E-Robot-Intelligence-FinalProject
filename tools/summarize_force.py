#!/usr/bin/env python3
"""Paired summary of tools/run_force_eval.sh: success and table-force stops with (force) and without (base) the per-round selection.
  python tools/summarize_force.py results/isaac/learn_eval/force [condition] [reference condition, default base]"""
import glob
import json
import os
import sys
from collections import Counter, defaultdict
from math import comb, sqrt


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def wilson(k, n, z=1.96):
    c, h = (k / n + z * z / 2 / n) / (1 + z * z / n), z * sqrt(k / n * (1 - k / n) / n + z * z / 4 / n / n) / (1 + z * z / n)
    return f"{k}/{n} ({100 * k / n:.1f}%) [{100 * (c - h):.1f}, {100 * (c + h):.1f}]"


NEW = sys.argv[2] if len(sys.argv) > 2 else "force"
REF = sys.argv[3] if len(sys.argv) > 3 else "base"
D = {REF: {}, NEW: {}}
for f in glob.glob(os.path.join(sys.argv[1], "*", "rows.jsonl")):
    cond = os.path.basename(os.path.dirname(f)).split("_")[0]
    if cond not in D:
        continue
    for line in open(f):
        r = json.loads(line)
        D[cond][r["pool"], r["thickness_mm"], r["seed"]] = r
keys = sorted(set(D[REF]) & set(D[NEW]))
bad = [k for k in keys if D[REF][k]["asset"] != D[NEW][k]["asset"]]
print(f"paired {len(keys)} ({REF} {len(D[REF])}, {NEW} {len(D[NEW])}), object mismatches {len(bad)}")
METRICS = {"success": lambda r: bool(r["success"]), "force stop": lambda r: r["result"] == "safety:robot_table_force",
           "push force stop": lambda r: r["result"] == "safety:robot_table_force" and r["stage"] == "push"}


def block(name, ks):
    print(f"== {name}")
    for m, fn in METRICS.items():
        b, f = [fn(D[REF][k]) for k in ks], [fn(D[NEW][k]) for k in ks]
        ob, of = sum(x and not y for x, y in zip(b, f)), sum(y and not x for x, y in zip(b, f))
        print(f"  {m:16s} base {wilson(sum(b), len(b))}  {NEW} {wilson(sum(f), len(f))}  only {REF} {ob} only {NEW} {of} p {mcnemar(ob, of):.3g}")


for pool in sorted({k[0] for k in keys}):
    block(pool, [k for k in keys if k[0] == pool])
block("all", keys)
for c in D:
    print(c, Counter(D[c][k]["result"] for k in keys).most_common())
cat = defaultdict(list)
for k in keys:
    cat[D[REF][k]["asset"].split("/")[0]].append(k)
print("category: reference / new / n: " + ", ".join(
    f"{c} {sum(D[REF][k]['success'] for k in v)}/{sum(D[NEW][k]['success'] for k in v)}/{len(v)}" for c, v in sorted(cat.items())))
ch = [k for k in keys if any(a != D[NEW][k]["a_rounds"][0] for a in D[NEW][k].get("a_rounds") or [])]
sw = [k for k in ch if len({a[0] >= 0.5 for a in D[NEW][k]["a_rounds"]}) > 1]
print(f"{NEW}: parameters re-chosen in {len(ch)} episodes, push mode switched in {len(sw)} (success {sum(D[NEW][k]['success'] for k in sw)}, "
      f"same episodes in {REF} {sum(D[REF][k]['success'] for k in sw)})")

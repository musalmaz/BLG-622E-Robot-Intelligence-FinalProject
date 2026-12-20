#!/usr/bin/env python3
"""I5 summary (results/isaac/i5): success per pool and condition (Wilson 95 %), per thickness, per object, flat vs not flat, and exact
McNemar rule vs no_recovery on the same (pool, thickness, seed) episodes.
  python3 tools/summarize_i5.py [results/isaac/i5]"""
import collections
import json
import os
import sys
from math import comb, sqrt

D = sys.argv[1] if len(sys.argv) > 1 else "results/isaac/i5"
POOLS = ("seen", "unseen_instance", "unseen_class")
CONDS = ("rule", "no_recovery")
# top face more than 1 mm (median) below the bounding box top, scaled to a 10 mm object (mesh surface sampling, docs/isaac_I5_notlar.md)
NOT_FLAT = {"Magazine/Magazine1", "Magazine/Magazine3", "Magazine/Magazine4", "Magazine/Magazine5", "Magazine/Magazine6",
            "Painting/Painting1", "Painting/Painting3", "Painting/Painting4"}


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / 2 / n) / d
    h = z * sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return c - h, c + h


def mcnemar(a, b):
    keys = set(a) & set(b)
    x = sum(a[k]["success"] and not b[k]["success"] for k in keys)
    y = sum(b[k]["success"] and not a[k]["success"] for k in keys)
    n = x + y
    p = min(1.0, 2 * sum(comb(n, j) for j in range(min(x, y) + 1)) / 2 ** n) if n else 1.0
    return len(keys), x, y, p


R = {}
for c in CONDS:
    for p in POOLS:
        f = os.path.join(D, f"{c}_{p}.jsonl")
        if os.path.exists(f):
            R[c, p] = {(r["pool"], r["thickness_mm"], r["seed"]): r for r in map(json.loads, filter(str.strip, open(f)))}

print("pool             cond         success        Wilson95        top failures")
for p in POOLS:
    for c in CONDS:
        rows = list(R.get((c, p), {}).values())
        k, n = sum(r["success"] for r in rows), len(rows)
        lo, hi = wilson(k, n)
        fails = collections.Counter(r["result"] for r in rows if not r["success"]).most_common(4)
        print(f"{p:16s} {c:12s} {k:3d}/{n:3d} {100 * k / max(n, 1):5.1f}%  [{100 * lo:4.1f},{100 * hi:4.1f}]  {fails}")
    if ("rule", p) in R and ("no_recovery", p) in R:
        n, x, y, pv = mcnemar(R["rule", p], R["no_recovery", p])
        print(f"{'':16s} McNemar rule vs no_recovery on {n}: only rule {x}, only no_recovery {y}, p = {pv:.3g}")

print("\nper thickness (rule / no_recovery), successes of 50")
for p in POOLS:
    line = []
    for t in (2, 3, 5, 7, 10):
        v = [sum(r["success"] for r in R.get((c, p), {}).values() if r["thickness_mm"] == t) for c in CONDS]
        line.append(f"{t:g} mm {v[0]}/{v[1]}")
    print(f"{p:16s} " + "  ".join(line))

print("\nflat vs not flat objects (rule)")
for p in POOLS:
    rows = list(R.get(("rule", p), {}).values())
    for lab, sel in (("flat", lambda r: r["asset"] not in NOT_FLAT), ("not flat", lambda r: r["asset"] in NOT_FLAT)):
        rr = [r for r in rows if sel(r)]
        if rr:
            k = sum(r["success"] for r in rr)
            lo, hi = wilson(k, len(rr))
            print(f"{p:16s} {lab:9s} {k:3d}/{len(rr):3d} {100 * k / len(rr):5.1f}% [{100 * lo:4.1f},{100 * hi:4.1f}]")

print("\nper object (rule; no_recovery)")
for p in POOLS:
    by = collections.defaultdict(lambda: [0, 0, 0, 0])
    for c_i, c in enumerate(CONDS):
        for r in R.get((c, p), {}).values():
            by[r["asset"]][2 * c_i] += r["success"]
            by[r["asset"]][2 * c_i + 1] += 1
    print(p + ": " + ", ".join(f"{a.split('/')[-1]}{'*' if a in NOT_FLAT else ''} {v[0]}/{v[1]}; {v[2]}/{v[3]}"
                               for a, v in sorted(by.items())))

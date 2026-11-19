"""Paired comparison of two eval jsonl files on (shape, thickness, seed): success per cell, Wilson 95% CI, exact McNemar.
python3 tools/faz9_pair.py NEW.jsonl OLD.jsonl [--by thickness_mm]"""
import argparse
import collections
import json
from math import comb, sqrt


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def mcnemar(b, c):
    n = b + c
    if n == 0:
        return 1.0
    k = min(b, c)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


p = argparse.ArgumentParser()
p.add_argument("new")
p.add_argument("old")
p.add_argument("--by", nargs="+", default=["shape", "thickness_mm"])
a = p.parse_args()
key = lambda r: (r["shape"], r["thickness_mm"], r["seed"])
new = {key(r): r for r in map(json.loads, open(a.new))}
old = {key(r): r for r in map(json.loads, open(a.old))}
common = sorted(set(new) & set(old))
groups = collections.defaultdict(list)
for k in common:
    groups[tuple(new[k][f] for f in a.by)].append(k)
groups[("all",)] = common
print(f"{'cell':18s} {'n':>4s} {'new %':>7s} {'old %':>7s}  new-only/old-only  p     skills(new)")
for g, ks in groups.items():
    n = len(ks)
    kn = sum(new[k]["success"] for k in ks)
    ko = sum(old[k]["success"] for k in ks)
    b = sum(new[k]["success"] and not old[k]["success"] for k in ks)
    c = sum(old[k]["success"] and not new[k]["success"] for k in ks)
    sk = collections.Counter(new[k].get("skill", new[k].get("cond")) for k in ks)
    lo, hi = wilson(kn, n)
    print(f"{'/'.join(map(str, g)):18s} {n:4d} {100 * kn / n:7.1f} {100 * ko / n:7.1f}  {b:3d}/{c:<3d}            {mcnemar(b, c):.3f} "
          f"{dict(sk)}  new CI [{lo:.1f}-{hi:.1f}]")
fails = collections.Counter(new[k]["result"] for k in common if not new[k]["success"])
print("new failures:", dict(fails))
print("old failures:", dict(collections.Counter(old[k]["result"] for k in common if not old[k]["success"])))

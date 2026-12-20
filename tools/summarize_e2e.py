#!/usr/bin/env python3
"""E2E summary (results/isaac/e2e): scene-class accuracy, selected-skill distribution, success per family and per selected skill
(Wilson 95 %), failure reasons, and exact McNemar selector vs only edge_slide (only_c_flat) on the same flat episodes.
  python3 tools/summarize_e2e.py [results/isaac/e2e]"""
import collections
import json
import os
import sys

from math import comb, sqrt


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


D = sys.argv[1] if len(sys.argv) > 1 else "results/isaac/e2e"
FAMILIES = ("flat", "plate", "pen", "cloth")


def load(name):
    p = os.path.join(D, name + ".jsonl")
    if not os.path.exists(p):
        return {}
    rows = [json.loads(l) for l in open(p) if l.strip()]
    return {(r["asset"], r["thickness_mm"], r["seed"]): r for r in rows}


def pct(k, n):
    lo, hi = wilson(k, n)
    return f"{k:3d}/{n:3d} {100 * k / max(n, 1):5.1f}% [{100 * lo:4.1f},{100 * hi:5.1f}]"


R = {f: load(f) for f in FAMILIES}
print("scene class (true -> predicted)")
for f, rows in R.items():
    if rows:
        print(f"  {f:6s} n={len(rows):3d}  {dict(collections.Counter(r['pred_class'] for r in rows.values()))}")

print("\nsuccess per family; selected skills")
for f, rows in R.items():
    if not rows:
        continue
    k = sum(r["success"] for r in rows.values())
    sel = collections.Counter(r["selected"] for r in rows.values())
    fails = collections.Counter(r["result"] for r in rows.values() if not r["success"]).most_common(4)
    print(f"  {f:6s} {pct(k, len(rows))}  selected {dict(sel)}  failures {fails}")
    for s in sel:
        ss = [r for r in rows.values() if r["selected"] == s]
        print(f"         {str(s):14s} {pct(sum(r['success'] for r in ss), len(ss))}")

F = R["flat"]
if F:
    print("\nflat family per thickness: selected skill and success")
    for t in sorted({r["thickness_mm"] for r in F.values()}):
        rs = [r for r in F.values() if r["thickness_mm"] == t]
        sel = collections.Counter(r["selected"] for r in rs)
        print(f"  {t:2d} mm {pct(sum(r['success'] for r in rs), len(rs))}  {dict(sel)}")
    print("\nflat family: why direct_pinch was not applicable (episodes where it was not)")
    why = collections.Counter(x for r in F.values() if not r.get("applicable", {}).get("direct_pinch", True) for x in r.get("reasons", {}).get("direct_pinch", []))
    print("  ", dict(why))

C = load("only_c_flat")
if F and C:
    n, x, y, p = mcnemar(F, C)
    kf = sum(F[k]["success"] for k in set(F) & set(C))
    kc = sum(C[k]["success"] for k in set(F) & set(C))
    print(f"\nselector vs only edge_slide on {n} common flat episodes: selector {kf}, only C {kc}; "
          f"only selector {x}, only C {y}, McNemar p = {p:.3g}")
    diff = [k for k in set(F) & set(C) if F[k]["selected"] != "edge_slide"]
    if diff:
        n2, x2, y2, p2 = mcnemar({k: F[k] for k in diff}, {k: C[k] for k in diff})
        print(f"  on the {n2} episodes where the selector did not choose edge_slide: selector "
              f"{sum(F[k]['success'] for k in diff)}, only C {sum(C[k]['success'] for k in diff)}; "
              f"only selector {x2}, only C {y2}, p = {p2:.3g}")

# final system (Isaac order, in-fixture-fraction classifier): flat and cloth rows are unchanged by both (no fixture, no lip skill
# applicable), plate and pen from the second round. Only-C: edge_slide forced on every family.
FINAL = {"flat": "flat", "plate": "plate_isaac", "pen": "pen_isaac", "cloth": "cloth"}
ONLY_C = {f: "only_c_" + f for f in FAMILIES}
if all(os.path.exists(os.path.join(D, v + ".jsonl")) for v in FINAL.values()):
    print("\nfirst round (formulation order, median-pixel classifier) vs final, same episodes")
    for f in ("plate", "pen"):
        a, b = load(f), load(FINAL[f])
        if a and b:
            n, x, y, p = mcnemar(b, a)
            print(f"  {f:6s} first {pct(sum(r['success'] for r in a.values()), len(a))}  final "
                  f"{pct(sum(r['success'] for r in b.values()), len(b))}  only final {x}, only first {y}, p = {p:.3g}  "
                  f"final class {dict(collections.Counter(r['pred_class'] for r in b.values()))} "
                  f"selected {dict(collections.Counter(r['selected'] for r in b.values()))}")
    print("\nfinal system vs only C")
    allF, allC = {}, {}
    for f in FAMILIES:
        a, c = load(FINAL[f]), load(ONLY_C[f])
        allF.update({(f,) + k: v for k, v in a.items()})
        allC.update({(f,) + k: v for k, v in c.items()})
        if a and c:
            n, x, y, p = mcnemar(a, c)
            print(f"  {f:6s} final {pct(sum(r['success'] for r in a.values()), len(a))}  only C "
                  f"{pct(sum(r['success'] for r in c.values()), len(c))}  only final {x}, only C {y}, p = {p:.3g}  "
                  f"only-C failures {collections.Counter(r['result'] for r in c.values() if not r['success']).most_common(3)}")
    n, x, y, p = mcnemar(allF, allC)
    print(f"  all    final {pct(sum(r['success'] for r in allF.values()), len(allF))}  only C "
          f"{pct(sum(r['success'] for r in allC.values()), len(allC))}  only final {x}, only C {y}, p = {p:.3g}")
    fam_mean = [sum(r["success"] for r in load(FINAL[f]).values()) / max(len(load(FINAL[f])), 1) for f in FAMILIES]
    c_mean = [sum(r["success"] for r in load(ONLY_C[f]).values()) / max(len(load(ONLY_C[f])), 1) for f in FAMILIES]
    print(f"  family-weighted (each family 1/4): final {100 * sum(fam_mean) / 4:.1f}%, only C {100 * sum(c_mean) / 4:.1f}%")

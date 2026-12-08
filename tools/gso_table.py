#!/usr/bin/env python
"""GSO pool vs the Phase 8 FlatLab pools (same system, seeds and thicknesses; different objects, so unpaired).
Prints success with a Wilson 95 % interval per pool and thickness, then per GSO asset, and the failure results.
  python tools/gso_table.py"""
import json
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

POOLS = {"seen": "results/faz8/gen_seen", "unseen_instance": "results/faz8/gen_unseen_instance",
         "unseen_class": "results/faz8/gen_unseen_class", "gso": "results/gso"}
TH = [2, 3, 5, 7, 10]


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    c = (p + z * z / (2 * n)) / (1 + z * z / n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return c - h, c + h


def rows(d):
    return [json.loads(l) for f in sorted(Path(d).glob("plan_fixed_grip_g20.jsonl")) for l in open(f)]


print("| pool | n | success % [95 % CI] | " + " | ".join(f"{t} mm" for t in TH) + " |")
print("|---|---|---|" + "---|" * len(TH))
for name, d in POOLS.items():
    R = rows(d)
    if not R:
        continue
    k = sum(r["success"] for r in R)
    lo, hi = wilson(k, len(R))
    cells = [f"{sum(r['success'] for r in R if r['thickness_mm'] == t)}/{sum(r['thickness_mm'] == t for r in R)}" for t in TH]
    print(f"| {name} | {len(R)} | {100 * k / len(R):.1f} [{100 * lo:.1f}-{100 * hi:.1f}] | " + " | ".join(cells) + " |")

R = rows(POOLS["gso"])
by = defaultdict(list)
for r in R:
    by[r.get("asset", "?")].append(r["success"])
print("\n| GSO asset | success |\n|---|---|")
for n, s in sorted(by.items(), key=lambda kv: np.mean(kv[1])):
    print(f"| {n.removeprefix('gso/')} | {sum(s)}/{len(s)} |")
print("\nfailures:", dict(Counter(str(r["result"]) for r in R if not r["success"])))

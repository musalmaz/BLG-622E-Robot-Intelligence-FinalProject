#!/usr/bin/env python3
"""FlatLab-protocol test (tools/run_flatlab_bench.sh): success per category and arm, and the failures.
  python tools/summarize_flatlab_bench.py [results/isaac/flatlab_bench]"""
import collections
import json
import math
import sys

root = sys.argv[1] if len(sys.argv) > 1 else "results/isaac/flatlab_bench"
ARMS, R = ("camera", "camera_v2", "sim"), {}
for t in ARMS:
    for f in ("sheets", "garments"):
        for r in map(json.loads, open(f"{root}/{f}_{t}.jsonl")):
            R[t, r["asset"], r["seed"]] = r
K = sorted({k[1:] for k in R})
for g in ("Scarf", "Towel", "Shorts", "Skirt", ""):
    k = [x for x in K if x[0].startswith(g)]
    print(f"{g or 'ALL':7s}", *(f"{t} {sum(bool(R[t, *x]['success']) for x in k)}/{len(k)} (own {sum(bool(R[t, *x].get('own_hold')) for x in k)})" for t in ARMS if all((t, *x) in R for x in k)), sep=" | ")
for a, b in (("camera", "camera_v2"), ("camera_v2", "sim")):
    p, q = (sum(bool(R[u, *x]["success"]) and not R[v, *x]["success"] for x in K) for u, v in ((a, b), (b, a)))
    n = p + q
    print(f"{a} only {p}, {b} only {q}, exact McNemar p {min(1, 2 * sum(math.comb(n, i) for i in range(min(p, q) + 1)) / 2 ** n):.2g}")
for t in ARMS:
    X = [R[t, *x] for x in K]
    print(t, "wrong belief", sum(bool(r.get("believed")) != bool(r["success"]) for r in X), "| > 100 N", sum((r.get("f_ext_peak") or 0) > 100 for r in X),
          "| class", dict(collections.Counter(str(r.get("pred_class")) for r in X)), "| failures", dict(collections.Counter(r["result"] for r in X if not r["success"])))
for x in K:
    r = R["camera_v2", *x]
    c = r.get("class_info") or {}
    if not r["success"]:
        print("  v2", *x, r["result"], r.get("pred_class"), "word", c.get("word"), "margin", c.get("cloth_margin"), "h", c.get("outline_h_mm"), "IoU", (c.get("mask_iou") or [])[:4], "force", r.get("f_ext_peak"), "sim", R["sim", *x]["success"])

#!/usr/bin/env python3
"""Detector against VLM localisation (tools/run_vlm_locate.sh), paired.  python tools/summarize_vlm_locate.py results/isaac/vlm_locate_v2"""
import json
import math
import sys

A = {}
for t in ("detector", "vlm"):
    for r in map(json.loads, open(f"{sys.argv[1]}/{t}.jsonl")):
        A[t, r["asset"], r["seed"]] = r
K = sorted(k[1:] for k in A if k[0] == "vlm" and ("detector", *k[1:]) in A)
print("paired", len(K), "of", len(A))
for t in ("detector", "vlm"):
    X = [A[t, *k] for k in K]
    print(f"{t:9s} success {sum(bool(r['success']) for r in X)} own {sum(bool(r.get('own_hold')) for r in X)} first left mask > 0.8 {sum((r['class_info'].get('mask_iou') or [0])[0] > .8 for r in X)}",
          f"class cloth {sum(r.get('pred_class') == 'cloth' for r in X)} > 100 N {[round(r['f_ext_peak']) for r in X if (r.get('f_ext_peak') or 0) > 100]} wrong belief {sum(bool(r['believed']) != bool(r['success']) for r in X)}",
          *(f"{c} {sum(bool(A[t, *k]['success']) for k in K if k[0].startswith(c))}/{sum(k[0].startswith(c) for k in K)}" for c in ("Scarf", "Towel")))
p, q = (sum(bool(A[a, *k]["success"]) and not A[b, *k]["success"] for k in K) for a, b in (("vlm", "detector"), ("detector", "vlm")))
print(f"only vlm {p}, only detector {q}, exact McNemar p {min(1, 2 * sum(math.comb(p + q, j) for j in range(min(p, q) + 1)) / 2 ** (p + q)):.2g}")
for k, r in A.items():
    c = r["class_info"]
    if not r["success"]:
        print("  ", *k, r["result"], r.get("pred_class"), c.get("word"), "h", c.get("outline_h_mm"), "margin", c.get("cloth_margin"), (c.get("mask_iou") or [])[:3], "F", r.get("f_ext_peak"))

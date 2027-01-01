#!/usr/bin/env python3
"""Old (detector + rule) against new camera-only system (the VLM finds the object and chooses the skill), tools/run_vlm_system.sh, paired per family.
  python tools/summarize_vlm_system.py [results/isaac/vlm_system]"""
import json
import math
import os
import sys

root = sys.argv[1] if len(sys.argv) > 1 else "results/isaac/vlm_system"
A = {}
for g in ("cloth", "plate", "pen", "flat", "big"):
    for t in ("old", "new"):
        f = f"{root}/{g}_{t}.jsonl"
        for r in map(json.loads, open(f)) if os.path.exists(f) else ():
            A[t, g, r["asset"], r["seed"]] = r
for g in ("cloth", "plate", "pen", "flat", "big", ""):
    K = sorted(k[1:] for k in A if k[0] == "new" and k[1].startswith(g) and ("old", *k[1:]) in A)
    print(f"{g or 'ALL':6s} paired {len(K)}")
    for t in ("old", "new"):
        X = [A[(t, *k)] for k in K]
        print(f"   {t:8s} success {sum(bool(r['success']) for r in X)} | first mask > 0.8 {sum(((r.get('class_info') or {}).get('mask_iou') or [0])[0] > .8 for r in X)} | class right",
              f"{sum(r.get('pred_class') == r['true_class'] for r in X)} | > 100 N {sum((r.get('f_ext_peak') or 0) > 100 for r in X)} | strict cloth {sum(bool(r.get('own_hold')) for r in X)} | wrong belief {sum(bool(r.get('believed')) != bool(r['success']) for r in X)}")
p, q = (sum(bool(A[(u, *k)]["success"]) and not A[(v, *k)]["success"] for k in K) for u, v in (("new", "old"), ("old", "new")))
print(f"only new {p}, only old {q}, exact McNemar p {min(1, 2 * sum(math.comb(p + q, i) for i in range(min(p, q) + 1)) / 2 ** (p + q)):.2g}")
for k in K:
    for t in ("old", "new"):
        r = A[(t, *k)]
        c = r.get("class_info") or {}
        if not r["success"] or (r.get("f_ext_peak") or 0) > 100 or r.get("pred_class") != r["true_class"]:
            print("  ", t, *k, r["result"], r.get("pred_class"), c.get("word"), "h", c.get("outline_h_mm"), "margin", c.get("cloth_margin"), "vlm", c.get("vlm"), "IoU", (c.get("mask_iou") or [])[:3], "N", round(r.get("f_ext_peak") or 0))

#!/usr/bin/env python3
"""Detector against VLM as object finder on the scenes the detector already solves (tools/run_vlm_regress.sh), paired per family.
  python tools/summarize_vlm_regress.py [results/isaac/vlm_regress]"""
import json
import math
import os
import sys

root = sys.argv[1] if len(sys.argv) > 1 else "results/isaac/vlm_regress"
A = {}
for g in ("cloth", "plate", "pen", "flat"):
    for t in ("detector", "vlm"):
        f = f"{root}/{g}_{t}.jsonl"
        for r in map(json.loads, open(f)) if os.path.exists(f) else ():
            A[t, g, r["asset"], r["seed"]] = r
for g in ("cloth", "plate", "pen", "flat", ""):
    K = sorted(k[1:] for k in A if k[0] == "vlm" and k[1].startswith(g) and ("detector", *k[1:]) in A)
    print(f"{g or 'ALL':6s} paired {len(K)}")
    for t in ("detector", "vlm"):
        X = [A[(t, *k)] for k in K]
        print(f"   {t:8s} success {sum(bool(r['success']) for r in X)} | first mask > 0.8 {sum(((r.get('class_info') or {}).get('mask_iou') or [0])[0] > .8 for r in X)} | class right",
              f"{sum(r.get('pred_class') == r['true_class'] for r in X)} | > 100 N {sum((r.get('f_ext_peak') or 0) > 100 for r in X)} | wrong belief {sum(bool(r.get('believed')) != bool(r['success']) for r in X)}")
p, q = (sum(bool(A[(u, *k)]["success"]) and not A[(v, *k)]["success"] for k in K) for u, v in (("vlm", "detector"), ("detector", "vlm")))
print(f"only vlm {p}, only detector {q}, exact McNemar p {min(1, 2 * sum(math.comb(p + q, i) for i in range(min(p, q) + 1)) / 2 ** (p + q)):.2g}")
for k in K:
    for t in ("detector", "vlm"):
        r = A[(t, *k)]
        c = r.get("class_info") or {}
        if not r["success"] or (r.get("f_ext_peak") or 0) > 100 or r.get("pred_class") != r["true_class"]:
            print("  ", t, *k, r["result"], r.get("pred_class"), c.get("word"), "h", c.get("outline_h_mm"), "margin", c.get("cloth_margin"), "IoU", (c.get("mask_iou") or [])[:3], "N", round(r.get("f_ext_peak") or 0))

#!/usr/bin/env python3
"""Camera-only against simulator masks, paired (tools/run_e2e_vision.sh): python3 tools/summarize_vision.py <dir>"""
import collections
import glob
import json
import os
import sys
from math import comb

D = {}
for f in sorted(glob.glob(sys.argv[1] + "/*.jsonl")):
    n, c = os.path.basename(f)[:-6].rsplit("_", 1)
    D[n, c] = {(r["asset"], r["thickness_mm"], r["seed"]): r for r in map(json.loads, open(f))}
tot, L = collections.Counter(), []
for n in sorted({k[0] for k in D}):
    V, S = D.get((n, "vision"), {}), D.get((n, "sim"), {})
    K = V.keys() & S.keys()
    c = collections.Counter((bool(V[k]["success"]), bool(S[k]["success"])) for k in K)
    tot += c
    iou = [min([i for i in V[k]["class_info"]["mask_iou"] if i >= 0] or [0]) for k in K]
    ghost = sum(-1.0 in V[k]["class_info"]["mask_iou"] for k in K)
    print(f"{n:8s} n {len(K)} (vision {len(V)}, sim {len(S)}): vision {c[1, 1] + c[1, 0]} sim {c[1, 1] + c[0, 1]} | class right {sum(V[k]['pred_class'] == V[k]['true_class'] for k in K)}"
          f" | episodes with a mask IoU < 0.8: {sum(i < .8 for i in iou)}, mask without object: {ghost} | vision fails {dict(collections.Counter(V[k]['result'] for k in K if not V[k]['success']))}"
          f" | sim fails {dict(collections.Counter(S[k]['result'] for k in K if not S[k]['success']))}")
    L += [(k, V[k]["pred_class"], V[k]["result"], V[k]["class_info"]["mask_iou"], V[k]["class_info"].get("cloth_margin")) for k in sorted(K) if not V[k]["success"] and S[k]["success"]]
a, b = tot[1, 0], tot[0, 1]
p = min(1, 2 * sum(comb(a + b, i) for i in range(min(a, b) + 1)) / 2 ** (a + b)) if a + b else 1
print(f"all n {sum(tot.values())}: vision {tot[1, 1] + a} sim {tot[1, 1] + b}, only vision {a}, only sim {b}, McNemar p {p:.3f}")
for x in L:
    print(*x)

#!/usr/bin/env python3
"""tools/vlm_select.py: share of scenes with the right skill. rule = isaac/e2e.py; q<k> = the VLM alone; q<k>+m = its best skill among those the measurements permit;
+md: and in doubt the cloth pinch first, as the rule does.
  python tools/summarize_vlm_select.py <dir> [...] [--errors q3+m]"""
import json
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from vlm_select import TRUE, allowed  # noqa: E402

DOUBT = -4.0                     # +md: cloth first also in doubt, as the rule (e2e.CLOTH_UNSURE); set on the development images
args = sys.argv[1:]
show = args.pop(args.index("--errors") + 1) if "--errors" in args else None
dirs = [x for x in args if x != "--errors"]
T, tot, sec = {}, {}, {}
for d in dirs:
    R = {r["i"]: r for r in map(json.loads, open(f"{d}/rule.jsonl"))}
    C = {"rule": {i: r["skill"] for i, r in R.items()}}
    for f in sorted(os.listdir(d)):
        if f.startswith("vlm_"):
            k, V = f[4:-6], {v["i"]: v for v in map(json.loads, open(f"{d}/{f}"))}
            if len(V) < len(R):
                print("incomplete", d, f, len(V), len(R))
                continue
            sec.setdefault(k, []).extend(v["s"] for v in V.values())
            C[k] = {i: max(V[i]["p"], key=V[i]["p"].get) for i in R}
            C[k + "+m"] = {i: max(sorted(allowed(r)), key=V[i]["p"].get) for i, r in R.items()}
            C[k + "+md"] = {i: "G" if c == "L" and "G" in allowed(R[i]) and V[i]["p"]["G"] - V[i]["p"]["L"] > DOUBT else c for i, c in C[k + "+m"].items()}
    for k, c in C.items():
        ok = {i: c[i] == TRUE[r["family"]] for i, r in R.items()}
        T[d, k] = ok
        tot.setdefault(k, {}).update({(d, i): v for i, v in ok.items()})
        if k == show:
            for i, r in R.items():
                if not ok[i]:
                    print("  ", d.split("/")[-1], i, r["asset"], "->", c[i], "| rule", r["skill"], r["cls"], "h", r["h"], "margin", r["margin"], "iou", r["iou"], "cm", r["size_cm"])
ks = list(tot)
print(f"{'':14s}", *(f"{k:>9s}" for k in ks))
for d in dirs:
    print(f"{'/'.join(d.rstrip('/').split('/')[-2:])[-14:]:14s}", *(f"{sum(T[d, k].values()):>5d}/{len(T[d, k]):<3d}" if (d, k) in T else f"{'-':>9s}" for k in ks))
print(f"{'all':14s}", *(f"{sum(tot[k].values()):>5d}/{len(tot[k]):<3d}" for k in ks))
for k in ks[1:]:
    X = [(tot["rule"][x], tot[k][x]) for x in tot[k]]
    b, c = sum(p and not q for p, q in X), sum(q and not p for p, q in X)
    n = b + c
    print(f"rule - {k}: only rule {b}, only VLM {c}, McNemar p {min(1, 2 * sum(math.comb(n, j) for j in range(min(b, c) + 1)) / 2 ** n):.2g}")
print("median s per question", {k: sorted(v)[len(v) // 2] for k, v in sec.items()})

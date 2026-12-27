#!/usr/bin/env python3
"""L against the hand-written skills and FlatLab's push, paired (tools/run_lrule.sh): python3 tools/summarize_lrule.py <dir>"""
import collections
import contextlib
import io
import json
import os
import sys

D = sys.argv[1]
sys.argv = sys.argv[:1] + ["results/none"]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
with contextlib.redirect_stdout(io.StringIO()):
    from summarize_e2e import mcnemar, pct
RIGID = ["rigid2", "rigid3", "rigid5", "rigid7", "rigid10"]
A = {}
for o in ("learned", "isaac", "flatlab", "flatlabfine"):
    A[o] = {}
    for g in RIGID + ["plate"]:
        p = f"{D}/{g}_{o}.jsonl"
        if os.path.exists(p):
            A[o].update({(g, r["asset"], r["seed"]): r for r in map(json.loads, open(p))})
for o in list(A)[1:]:
    print(f"L against {o}")
    for nm, G in [(g, [g]) for g in RIGID + ["plate"]] + [("all rigid", RIGID), ("all", RIGID + ["plate"])]:
        k = [q for q in A["learned"].keys() & A[o].keys() if q[0] in G]
        if k:
            a, b = ({q: A[c][q] for q in k} for c in ("learned", o))
            print(f"  {nm:9s} L {pct(sum(r['success'] for r in a.values()), len(k))} | {o} {pct(sum(r['success'] for r in b.values()), len(k))} | paired n, only L, only {o}, p:", mcnemar(a, b))
for o, R in A.items():
    print(o, len(R), "fails", collections.Counter(r["result"] for r in R.values() if not r["success"]).most_common(8))

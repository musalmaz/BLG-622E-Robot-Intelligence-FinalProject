#!/usr/bin/env python3
"""Camera-only system with the errors of a real cell against none, paired (tools/run_robust.sh): python3 tools/summarize_robust.py <dir>"""
import collections
import glob
import json
import os
import sys
from math import comb

D = collections.defaultdict(dict)
for f in glob.glob(sys.argv[1] + "/*.jsonl"):
    fam, c = os.path.basename(f)[:-6].split("_", 1)
    D[c].update({(fam, r["asset"], r["seed"]): r for r in map(json.loads, open(f))})
fams = tuple(sorted({k[0] for v in D.values() for k in v}))
base = D["none"]
for c in sorted(D, key=lambda c: (c != "none", len(c))):
    K = D[c].keys() & base.keys()
    ok = {f: [bool(D[c][k]["success"]) for k in K if k[0] == f] for f in fams}
    a, b = sum(D[c][k]["success"] and not base[k]["success"] for k in K), sum(base[k]["success"] and not D[c][k]["success"] for k in K)
    p = min(1, 2 * sum(comb(a + b, i) for i in range(min(a, b) + 1)) / 2 ** (a + b)) if a + b else 1
    R = [D[c][k] for k in K]
    print(f"{c:26s} {sum(r['success'] for r in R)}/{len(K)}  " + "  ".join(f"{f} {sum(v)}/{len(v)}" for f, v in ok.items()) + f" | gained {a} lost {b} p {p:.3f}"
          f" | class wrong {sum(r['pred_class'] != r['true_class'] for r in R)}, belief wrong {sum(bool(r.get('believed')) != bool(r['success']) for r in R)}, force > 100 N {sum((r.get('f_ext_peak') or 0) > 100 for r in R)}")
    print("     ", dict(collections.Counter(r["result"] for r in R if not r["success"]).most_common(9)))

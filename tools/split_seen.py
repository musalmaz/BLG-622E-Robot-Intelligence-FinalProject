#!/usr/bin/env python3
"""Rigid results split into L's training objects and objects it never saw: python3 tools/split_seen.py"""
import glob, json, os, re, sys
from collections import defaultdict
from math import comb
sys.path.insert(0, "isaac")
from run_pools import POOLS
unseen = set(POOLS["learn_test_instance"]) | set(POOLS["learn_test_class"])
print("training objects", len(POOLS["learn_train"]), "unseen", len(unseen))
for d in ("results/isaac/lrule", "results/isaac/final"):
    D = defaultdict(dict)
    for f in glob.glob(d + "/rigid*.jsonl"):
        t, c = os.path.basename(f)[:-6].split("_", 1)
        D[c].update({(t, r["asset"], r["seed"]): bool(r["success"]) for r in map(json.loads, open(f))})
    base = "learned" if "learned" in D else "none"
    for name, keep in (("training", lambda o: o not in unseen), ("unseen", lambda o: o in unseen)):
        for c, v in sorted(D.items()):
            K = [k for k in v if keep(k[1])]
            a, b = sum(D[base][k] > v[k] for k in K), sum(D[base][k] < v[k] for k in K)
            p = min(1, 2 * sum(comb(a + b, i) for i in range(min(a, b) + 1)) / 2 ** (a + b))
            print(f"{d.split('/')[-1]:6s} {name:9s} {c:26s} {sum(v[k] for k in K)}/{len(K)} {100 * sum(v[k] for k in K) / len(K):.1f}%  vs {base}: only {base} {a}, only {c} {b}, p {p:.2g}")

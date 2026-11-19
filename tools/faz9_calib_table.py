"""Phase 9.3: per (file, shape, thickness) success of the forced direct pinch, with the failure reasons and the measured grip width."""
import collections
import glob
import json

for f in sorted(glob.glob("results/faz9/calib/**/*.jsonl", recursive=True)):
    rows = [json.loads(l) for l in open(f)]
    by = collections.defaultdict(list)
    for r in rows:
        by[(r["shape"], r["thickness_mm"])].append(r)
    print(f)
    for (sh, th) in sorted(by):
        rs = by[(sh, th)]
        ok = sum(r["success"] for r in rs)
        res = dict(collections.Counter(r["result"] for r in rs if not r["success"]))
        W = [r["features"]["W"] * 1e3 for r in rs]
        print(f"  {sh:5s} {th:>4}mm {ok:2d}/{len(rs)}  W {min(W):.0f}-{max(W):.0f} mm  fails {res}")

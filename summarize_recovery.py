#!/usr/bin/env python
"""Phase 6: summarize results/faz6/*.jsonl (paired: same seeds across conditions). Prints markdown tables and writes
results/faz6/summary.json."""
import collections
import json
import math
import os

D = "results/faz6"
CONDS = ["off", "fsm", "rule", "learned"]


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return ((c - h) / d, (c + h) / d)


def load(split, cond):
    path = f"{D}/{split}_{cond}.jsonl"
    if not os.path.exists(path):
        return {}
    return {r["seed"]: r for r in map(json.loads, open(path)) if True}


out = {}
for split in ["test_seen", "test_unseen"]:
    R = {c: load(split, c) for c in CONDS}
    if not R["off"]:
        continue
    seeds = sorted(set.intersection(*[set(R[c]) for c in CONDS if R[c]]))
    conds = [c for c in CONDS if R[c]]
    print(f"\n### {split}: {len(seeds)} paired episodes\n")
    print("| condition | success | 95% CI | 2/3 mm | 5/7 mm | 10 mm | recovered (of baseline failures) | lost (of baseline successes) | corrections/ep | steps/ep |")
    print("|---|---|---|---|---|---|---|---|---|---|")
    base = R["off"]
    for c in conds:
        rows = [R[c][s] for s in seeds]
        k = sum(r["success"] for r in rows)
        lo, hi = wilson(k, len(rows))
        by = collections.defaultdict(lambda: [0, 0])
        for r in rows:
            b = by[r["thickness_mm"]]
            b[0] += r["success"]; b[1] += 1
        ths = sorted(by)
        cell = lambda t: f"{by[t][0]}/{by[t][1]}" if t in by else "-"
        bf = [s for s in seeds if not base[s]["success"]]
        bs = [s for s in seeds if base[s]["success"]]
        rec = sum(R[c][s]["success"] for s in bf)
        lost = sum(not R[c][s]["success"] for s in bs)
        corr = sum(r["n_corrections"] for r in rows) / len(rows)
        st = sum(r["steps"] for r in rows) / len(rows)
        print(f"| {c} | {k}/{len(rows)} = {100 * k / len(rows):.1f}% | {100 * lo:.0f}-{100 * hi:.0f}% | {cell(ths[0])} | {cell(ths[1])} | "
              f"{cell(ths[2]) if len(ths) > 2 else '-'} | {rec}/{len(bf)} | {lost}/{len(bs)} | {corr:.2f} | {st:.0f} |")
        out[f"{split}/{c}"] = dict(n=len(rows), success=k, recovered=rec, baseline_failures=len(bf), lost=lost,
                                   baseline_successes=len(bs), corrections_per_ep=corr, steps_per_ep=st,
                                   by_thickness={str(t): by[t] for t in by})
    for c in conds:
        if c == "off":
            continue
        res = collections.Counter(R[c][s]["result"] for s in seeds if not R[c][s]["success"])
        print(f"\nfailure results with `{c}`: {dict(res.most_common(8))}")
        act = collections.Counter((l["type"], l["source"].split(":")[0], l["action"]) for s in seeds for l in R[c][s]["log"])
        print(f"actions with `{c}` (type, source, action): {dict(act.most_common(8))}")
json.dump(out, open(f"{D}/summary.json", "w"), indent=1)

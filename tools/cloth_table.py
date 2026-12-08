#!/usr/bin/env python
"""Table of tools/run_cloth_final.sh: success with a Wilson 95 % interval, scene split, attempts, alarms on the first pinch against the
same pinch without a monitor (open_p35, same seed), and two-sided exact McNemar tests on the paired seeds.
  python tools/cloth_table.py [results/cloth_final]"""
import glob
import json
import sys
from math import comb, sqrt

R = sys.argv[1] if len(sys.argv) > 1 else "results/cloth_final"
TAGS = ["open_p2", "open_p35", "rule_repeat", "gru_repeat", "rule_learned", "gru_learned"]
PAIRS = [("open_p2", "open_p35"), ("open_p35", "rule_repeat"), ("open_p35", "gru_repeat"), ("rule_repeat", "gru_repeat"),
         ("rule_repeat", "rule_learned"), ("gru_repeat", "gru_learned"), ("rule_learned", "gru_learned"),
         ("open_p35", "rule_learned"), ("open_p35", "gru_learned"), ("open_p2", "gru_learned")]


def wilson(k, n, z=1.96):
    p = k / n
    c, h = (p + z * z / (2 * n)) / (1 + z * z / n), z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
    return 100 * (c - h), 100 * (c + h)


def scene(r):
    d = r["difficulty"]
    return "hidden" if d["hidden"] else "fold" if d["fold"] else "flat"


D = {t: {r["seed"]: r for f in glob.glob(f"{R}/s?/{t}.jsonl") for r in map(json.loads, open(f))} for t in TAGS}
D = {t: d for t, d in D.items() if d}
base = D.get("open_p35", {})
print("| condition | success | 95 % CI | flat | fold | hidden | mean attempts | false alarms (1st pinch) | failures caught (1st pinch) |")
print("|---|---|---|---|---|---|---|---|---|")
for t, d in D.items():
    k, n = sum(r["success"] for r in d.values()), len(d)
    sc = [f"{sum(r['success'] for r in d.values() if scene(r) == s)}/{sum(scene(r) == s for r in d.values())}" for s in ("flat", "fold", "hidden")]
    fa = ca = "-"
    if not t.startswith("open"):
        al = {s: r["results"][0] == "alarm" for s, r in d.items() if s in base}
        good = [s for s in al if base[s]["success"]]
        bad = [s for s in al if not base[s]["success"]]
        fa, ca = f"{sum(al[s] for s in good)}/{len(good)}", f"{sum(al[s] for s in bad)}/{len(bad)}"
    lo, hi = wilson(k, n)
    print(f"| {t} | {k}/{n} | {lo:.1f}-{hi:.1f} | " + " | ".join(sc) + f" | {sum(r['n_attempts'] for r in d.values()) / n:.2f} | {fa} | {ca} |")
print("\n| A | B | only A | only B | p |\n|---|---|---|---|---|")
for a, b in PAIRS:
    if a in D and b in D:
        s = D[a].keys() & D[b].keys()
        x, y = sum(D[a][i]["success"] and not D[b][i]["success"] for i in s), sum(D[b][i]["success"] and not D[a][i]["success"] for i in s)
        p = min(1.0, 2 * sum(comb(x + y, j) for j in range(min(x, y) + 1)) / 2 ** (x + y))
        print(f"| {a} | {b} | {x} | {y} | {p:.3g} |")
print("\nepisodes without success:")
for t, d in D.items():
    for s, r in sorted(d.items()):
        if not r["success"]:
            print(f"  {t} {s} {scene(r)} results {r['results']} true {r['true_class']} alarm {r['alarm_class']}")

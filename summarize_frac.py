"""Faz 7: ince overhang_frac taramasi ozeti (oracle algi). Hucre basina basari ve en iyi frac araligi."""
import json, sys, collections
f = sys.argv[1] if len(sys.argv) > 1 else "results/faz7/frac_seen.jsonl"
R = [json.loads(l) for l in open(f)]
c = collections.defaultdict(lambda: [0, 0])
for r in R:
    c[(r["shape"], r["thickness_mm"], float(r["strategy"][5:]))][0] += r["success"]; c[(r["shape"], r["thickness_mm"], float(r["strategy"][5:]))][1] += 1
fr = sorted({k[2] for k in c})
print("| cell | " + " | ".join(f"{x:g}" for x in fr) + " | best fracs |\n|---|" + "---|" * (len(fr) + 1))
for s, t in sorted({(k[0], k[1]) for k in c}):
    v = [c[(s, t, x)] for x in fr]; m = max(a for a, _ in v)
    print(f"| {s} {t} mm | " + " | ".join(f"{a}/{b}" for a, b in v) + " | " + ",".join(f"{x:g}" for x, (a, _) in zip(fr, v) if a == m) + " |")
tot = {x: sum(c[k][0] for k in c if k[2] == x) for x in fr}; N = sum(c[k][1] for k in c if k[2] == fr[0])
print("overall:", {f"{x:g}": f"{v}/{N}" for x, v in tot.items()})

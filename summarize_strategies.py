"""Faz 7: oracle strateji taramasi ozeti -> results/faz7/best_by_cell.json (RQ4 referansi) ve tablo."""
import json, collections
R = [json.loads(l) for l in open("results/faz7/strategies.jsonl")]
names = ["slide_pinch_shallow", "slide_pinch_mid", "slide_pinch_deep"]
c = collections.defaultdict(lambda: [0, 0])
for r in R:
    k = (r["shape"], r["thickness_mm"], r["strategy"]); c[k][0] += r["success"]; c[k][1] += 1
best = {}
print("| cell | shallow | mid | deep | best |\n|---|---|---|---|---|")
for s, t in sorted({(k[0], k[1]) for k in c}):
    v = [c[(s, t, n)][0] for n in names]; n_ = c[(s, t, names[0])][1]
    b = max(range(3), key=lambda i: (v[i], -abs(i - 1)))      # esitlikte orta stratejiye yakin olan
    best[f"{s}_{t}"] = names[b]
    print(f"| {s} {t} mm | {v[0]}/{n_} | {v[1]}/{n_} | {v[2]}/{n_} | {names[b]} |")
json.dump(best, open("results/faz7/best_by_cell.json", "w"), indent=1)
tot = {n: sum(c[k][0] for k in c if k[2] == n) for n in names}; N = sum(c[k][1] for k in c if k[2] == names[0])
print("overall:", {n: f"{v}/{N}" for n, v in tot.items()}, "| best-per-cell:", sum(max(c[(s, t, n)][0] for n in names) for s, t in {(k[0], k[1]) for k in c}), "/", N)

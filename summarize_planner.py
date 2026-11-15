"""Faz 7: planlayici kosullarinin ozeti (eslestirilmis, ortak tohumlar): basari, strateji dogrulugu (RQ4), gecikme, hucre tablosu, McNemar.
  python summarize_planner.py > results/faz7/summary.md"""
import glob, json, os, collections
from math import comb

best = json.load(open("results/faz7/best_by_cell.json"))
R = {os.path.basename(f)[5:-6]: {(r["shape"], r["thickness_mm"], r["seed"]): r for r in map(json.loads, open(f))}
     for f in sorted(glob.glob("results/faz7/plan_*.jsonl"))}
common = set.intersection(*[set(v) for v in R.values()])
N = len(common)


def mcnemar(a, b):
    n01 = sum(1 for k in common if R[a][k]["success"] and not R[b][k]["success"])
    n10 = sum(1 for k in common if R[b][k]["success"] and not R[a][k]["success"])
    n = n01 + n10
    p = min(1.0, 2 * sum(comb(n, i) for i in range(min(n01, n10) + 1)) / 2 ** n) if n else 1.0
    return n01, n10, p


print(f"## Planlayici kosullari ({N} eslestirilmis bolum; tohum 600000+, kalinlik 2/3/5/7/10 mm, kutu+disk, gurultulu derinlik + ogrenilmis izleyici + kapali cevrim)\n")
print("| kosul | basari | ilk strateji = oracle referansi | karar gecikmesi (medyan, s) | fallback | yeniden planlama/bolum |\n|---|---|---|---|---|---|")
for name, d in R.items():
    rs = [d[k] for k in common]
    ok = sum(r["success"] for r in rs)
    lib = all(not r["strategies"][0].startswith(("frac_", "grip_")) for r in rs)
    hit = sum(r["strategies"][0] == best[r["shape"] + "_" + str(r["thickness_mm"])] for r in rs)
    acc = "%.0f%%" % (100 * hit / N) if lib else "-"
    lat = sorted(p["latency_s"] for r in rs for p in r["plans"][:1])
    fb = sum(p["source"] == "fallback" for r in rs for p in r["plans"])
    rep = sum(max(len(r["plans"]) - 1, 0) for r in rs) / N
    print(f"| {name} | {ok}/{N} = {100 * ok / N:.0f}% | {acc} | {lat[len(lat) // 2]:.1f} | {fb} | {rep:.2f} |" if lat else
          f"| {name} | {ok}/{N} = {100 * ok / N:.0f}% | {acc} | - | - | - |")
names = ["fixed_shallow", "rule", "fixed_frac_f0.5", "rule_frac", "vlm_gemma3-latest", "vlm_frac_gemma3-latest"]
cells = sorted({(k[0], k[1]) for k in common})
print("\n### Hucre bazinda basari\n\n| hucre | " + " | ".join(names) + " |\n|---|" + "---|" * len(names))
for c in cells:
    ks = [k for k in common if (k[0], k[1]) == c]
    print(f"| {c[0]} {c[1]} mm | " + " | ".join(f"{sum(R[n][k]['success'] for k in ks)}/{len(ks)}" for n in names) + " |")
print("\n### McNemar (kural karsisinda; yalniz-kural-basarili / yalniz-diger-basarili, iki yanli kesin p)\n")
for b in R:
    if b != "rule":
        n01, n10, p = mcnemar("rule", b)
        print(f"- rule vs {b}: {n01} / {n10}, p={p:.3f}")
print("\n### Basarisizlik nedenleri\n")
for name, d in R.items():
    print(f"- {name}: {dict(collections.Counter(str(d[k]['result']) for k in common if not d[k]['success']))}")

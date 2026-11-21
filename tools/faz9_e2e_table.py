#!/usr/bin/env python
"""Phase 9.8: tables of the end-to-end runs (tools/run_faz9_e2e98.sh, results/faz9/e2e98/).

Per scene: full system (auto) vs the Phase 8 system (C only) on the same seeds (paired, exact McNemar), the skills the system chose,
refusals (`infeasible`), and for the refused scenes whether a forced skill (C, A) picked the object up there (a refusal is right when
no skill succeeded on that scene). PYTHONPATH=. python tools/faz9_e2e_table.py [--dir results/faz9/e2e98] -> markdown on stdout"""
import argparse
import collections
import glob
import json
import os
from math import comb, sqrt

p = argparse.ArgumentParser()
p.add_argument("--dir", default="results/faz9/e2e98")
a = p.parse_args()

rows = collections.defaultdict(dict)            # (scene, shape, th, seed) -> {skill_req: row}
for f in sorted(glob.glob(f"{a.dir}/*.jsonl")):
    for line in open(f):
        r = json.loads(line)
        rows[(r["scene"], r["shape"], r["thickness_mm"], r["seed"])][r["skill_req"]] = r


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    p_ = k / n
    d = 1 + z * z / n
    c = (p_ + z * z / (2 * n)) / d
    h = z * sqrt(p_ * (1 - p_) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def group(k):
    sc, sh, th = k[0], k[1], k[2]
    if sc == "flat_table":
        return f"flat_table {sh} {th} mm"
    return f"{sc} {th} mm" if sc in ("card_drawer", "coin_table", "small_card", "short_card", "pen_table", "pen_holder") else sc


def pct(k, n):
    return f"{100 * k / n:.1f}" if n else "–"


keys = sorted(k for k in rows if "auto" in rows[k])
groups = collections.OrderedDict()
for k in keys:
    groups.setdefault(group(k), []).append(k)


def table(title, gs):
    print(f"\n### {title}\n")
    print("| sahne | n | sistem (auto) % | yalnız C (Faz 8) % | yalnız sistem / yalnız C | p | seçilen beceriler | ret | zorla C / A başarılı (ret edilenlerde) |")
    print("|---|---|---|---|---|---|---|---|---|")
    tot = collections.Counter()
    for g in gs:
        ks = groups[g]
        n = len(ks)
        s_auto = sum(rows[k]["auto"]["success"] for k in ks)
        has_c = [k for k in ks if "edge_slide" in rows[k]]
        s_c = sum(rows[k]["edge_slide"]["success"] for k in has_c)
        b = sum(rows[k]["auto"]["success"] and not rows[k]["edge_slide"]["success"] for k in has_c)
        c = sum(rows[k]["edge_slide"]["success"] and not rows[k]["auto"]["success"] for k in has_c)
        chosen = collections.Counter(str(rows[k]["auto"]["skill"]) for k in ks)
        ref = [k for k in ks if rows[k]["auto"]["result"] == "infeasible"]
        forced = []
        for sk, lab in (("edge_slide", "C"), ("direct_pinch", "A")):
            kk = [k for k in ref if sk in rows[k]]
            if kk:
                forced.append(f"{lab} {sum(rows[k][sk]['success'] for k in kk)}/{len(kk)}")
        print(f"| {g} | {n} | {pct(s_auto, n)} | {pct(s_c, len(has_c))} | {b} / {c} | {mcnemar(b, c):.3f} | "
              f"{', '.join(f'{s} {v}' for s, v in chosen.most_common())} | {len(ref)} | {', '.join(forced) or '–'} |")
        tot.update(n=n, auto=s_auto, c=s_c, nc=len(has_c), b=b, cc=c, ref=len(ref))
    lo, hi = wilson(tot["auto"], tot["n"])
    lo2, hi2 = wilson(tot["c"], tot["nc"])
    print(f"| **toplam** | {tot['n']} | **{pct(tot['auto'], tot['n'])}** [{lo:.1f}–{hi:.1f}] | {pct(tot['c'], tot['nc'])} [{lo2:.1f}–{hi2:.1f}] | "
          f"{tot['b']} / {tot['cc']} | {mcnemar(tot['b'], tot['cc']):.3g} | | {tot['ref']} | |")
    return tot


feasible_scenes = [g for g in groups if not g.startswith(("card_drawer", "coin_table", "small_card"))]
out_scope = [g for g in groups if g.startswith(("card_drawer", "coin_table", "small_card"))]
table("Kapsamdaki sahneler (görev yapılabilir)", feasible_scenes)
if out_scope:
    table("Kapsam dışı beklenen sahneler (doğru davranış: ret)", out_scope)

# failures of the full system on the feasible scenes
print("\nSistemin başarısızlıkları (kapsamdaki sahneler):")
fails = collections.Counter()
for g in feasible_scenes:
    for k in groups[g]:
        r = rows[k]["auto"]
        if not r["success"]:
            fails[(g, str(r["skill"]), str(r["result"]))] += 1
for (g, s, res), n in sorted(fails.items()):
    print(f"  {g}: {s} -> {res} x{n}")
reselect = sum(any(e.get("reselected") not in (None, rows[k]["auto"]["skill"]) for e in rows[k]["auto"].get("log", []))
               for k in keys)
retried = sum(bool(rows[k]["auto"].get("log")) for k in keys)
print(f"\nKapalı çevrim: {retried} bölümde en az bir yeniden deneme, {reselect} bölümde başka beceriye geçiş.")
print(f"Kaynak: {os.path.abspath(a.dir)}")

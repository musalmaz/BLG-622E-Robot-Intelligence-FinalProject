#!/usr/bin/env python
"""Phase 9.7: compare skill selectors offline on the scene x skill matrix (results/faz9/matrix, tools/run_faz9_matrix.sh).

For every scene instance (scene, shape, thickness, seed) the matrix holds the outcome of every executable skill on that very scene, so a
selector's choice is scored by lookup: the chosen skill's outcome, or for "none" a correct refusal when no skill succeeded there.
Selectors: rule, random, lr (leave-one-seed-out), lr without the applicability filter, vlm (filtered / unfiltered, per model), oracle.
PYTHONPATH=. python tools/faz9_selectors.py [--vlm gemma3:latest qwen2.5vl:3b] [--no-vlm] -> results/faz9/selectors.json + tables"""
import argparse
import collections
import glob
import json
import os
import zlib
from math import comb, sqrt

from thinobj.selector.selectors import LRSelector, RandomSelector, RuleSelector, VLMSelector

p = argparse.ArgumentParser()
p.add_argument("--matrix", default="results/faz9/matrix")
p.add_argument("--vlm", nargs="*", default=["gemma3:latest"])
p.add_argument("--no-vlm", action="store_true")
p.add_argument("--out", default="results/faz9/selectors.json")
a = p.parse_args()

# ---- load the matrix
inst = collections.defaultdict(dict)                   # key -> {skill: row}
for f in sorted(glob.glob(f"{a.matrix}/*.jsonl")):
    for line in open(f):
        r = json.loads(line)
        inst[(r["scene"], r["shape"], r["thickness_mm"], r["seed"])][r["skill_req"]] = r
keys = sorted(inst)
info = {}
for k in keys:
    rows = inst[k]
    any_row = next(r for r in rows.values() if r.get("features"))
    ok = {s for s, r in rows.items() if r["success"]}
    img = f"{a.matrix}/images/{k[0]}_{k[1]}_{k[2]}_{k[3]}.png"
    info[k] = dict(features=any_row["features"], applicable=any_row["applicable"], ok=ok, image=img, ran=set(rows))


def category(k):
    sc, sh, th = k[0], k[1], k[2]
    if sc == "flat_table":
        return f"flat {sh} {'thin (<7 mm)' if th < 7 else 'thick (>=7 mm)'}"
    return sc


# feasibility is decided per category: a category is infeasible when no skill succeeded on ANY of its scenes (e.g. the drawer). A single
# seed where every skill failed by chance stays feasible (refusing there is wrong).
_cat_ok = collections.defaultdict(bool)
for k in keys:
    _cat_ok[category(k)] |= bool(info[k]["ok"])


def feasible(k):
    return _cat_ok[category(k)]


def score(choice, k):
    """(picked up, decision correct)."""
    if choice is None:
        return False, not feasible(k)                   # refusing is right only in an infeasible category
    return choice in info[k]["ok"], choice in info[k]["ok"]


def mcnemar(b, c):
    n = b + c
    return 1.0 if n == 0 else min(1.0, 2 * sum(comb(n, i) for i in range(min(b, c) + 1)) / 2 ** n)


def wilson(k, n, z=1.96):
    if n == 0:
        return (0, 0)
    p_ = k / n
    d = 1 + z * z / n
    c = (p_ + z * z / (2 * n)) / d
    h = z * sqrt(p_ * (1 - p_) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


choices = {}
choices["oracle"] = {k: (sorted(info[k]["ok"])[0] if info[k]["ok"] else (None if not feasible(k) else sorted(info[k]["ran"])[0]))
                     for k in keys}
rule = RuleSelector()
choices["rule"] = {k: rule.select(info[k]["features"], info[k]["applicable"]) for k in keys}
rnd = RandomSelector(seed=7)
choices["random"] = {k: rnd.select(info[k]["features"], info[k]["applicable"], key=zlib.crc32(str(k).encode())) for k in keys}
seeds = sorted({k[3] for k in keys})
for filt, nm in ((True, "lr"), (False, "lr_nofilter")):
    ch = {}
    for s in seeds:                                       # leave one seed out
        train = collections.defaultdict(list)
        for k in keys:
            if k[3] != s:
                for sk, r in inst[k].items():
                    if r["result"] != "not_executable":
                        train[sk].append(r)
        sel = LRSelector(filtered=filt).fit(train)
        for k in keys:
            if k[3] == s:
                ch[k] = sel.select(info[k]["features"], info[k]["applicable"], candidates=sorted(info[k]["ran"]))
    choices[nm] = ch
vlm_stats = {}
if not a.no_vlm:
    for model in a.vlm:
        for filt in (True, False):
            nm = f"vlm_{model.split(':')[0]}" + ("" if filt else "_nofilter")
            sel = VLMSelector(model=model, filtered=filt)
            ch = {}
            for i, k in enumerate(keys):
                ch[k] = sel.select(info[k]["features"], info[k]["applicable"], image=info[k]["image"])
                if (i + 1) % 20 == 0:
                    print(f"  {nm}: {i + 1}/{len(keys)} {sel.stats}", flush=True)
            choices[nm] = ch
            vlm_stats[nm] = dict(sel.stats)

# ---- tables
cats = sorted({category(k) for k in keys})
res = {}
print(f"\n{len(keys)} scene instances, {len(seeds)} seeds; categories: {cats}\n")
print("| seçici | doğru karar % [%95 GA] | kaldırma (yapılabilir sahneler) | doğru ret (yapılamaz sahneler) | rule'a göre +/− | p |")
print("|---|---|---|---|---|---|")
feas = [k for k in keys if feasible(k)]
infeas = [k for k in keys if not feasible(k)]
for nm, ch in choices.items():
    dec = [score(ch[k], k)[1] for k in keys]
    pick = sum(score(ch[k], k)[0] for k in feas)
    refuse = sum(score(ch[k], k)[1] for k in infeas)
    b = sum(score(ch[k], k)[1] and not score(choices["rule"][k], k)[1] for k in keys)
    c = sum(score(choices["rule"][k], k)[1] and not score(ch[k], k)[1] for k in keys)
    lo, hi = wilson(sum(dec), len(keys))
    res[nm] = dict(correct=sum(dec), n=len(keys), pick=pick, n_feasible=len(feas), refuse=refuse, n_infeasible=len(infeas), vs_rule=[b, c],
                   p=mcnemar(b, c), per_category={}, choices=collections.Counter(str(v) for v in ch.values()))
    print(f"| {nm} | {100 * sum(dec) / len(keys):.1f} [{lo:.1f}–{hi:.1f}] | {pick}/{len(feas)} | {refuse}/{len(infeas)} | {b}/{c} | {mcnemar(b, c):.3f} |")
print("\nPer category (decision correct / n; most chosen skills):")
for cat in cats:
    ks = [k for k in keys if category(k) == cat]
    okset = collections.Counter(s for k in ks for s in info[k]["ok"])
    print(f"  {cat} (n={len(ks)}; skills that worked: {dict(okset)})")
    for nm, ch in choices.items():
        c_ = sum(score(ch[k], k)[1] for k in ks)
        res[nm]["per_category"][cat] = [c_, len(ks)]
        print(f"     {nm:22s} {c_:3d}/{len(ks)}  {dict(collections.Counter(str(ch[k]) for k in ks).most_common(3))}")
if vlm_stats:
    print("\nVLM calls:", vlm_stats)
os.makedirs(os.path.dirname(a.out), exist_ok=True)
json.dump(dict(results=res, vlm_stats=vlm_stats, n=len(keys)), open(a.out, "w"), indent=1, default=lambda o: dict(o) if isinstance(o, collections.Counter) else str(o))
print("saved", a.out)

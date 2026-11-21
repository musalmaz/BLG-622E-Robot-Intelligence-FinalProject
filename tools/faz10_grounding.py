#!/usr/bin/env python
"""Phase 10: score the grounders offline on the language-commanded scenes (eval_language.py output).

Per (scene, tier): the grounder's object choice; grounding is correct when it is the target. End to end: correct grounding AND the run on
the target succeeded (a wrong object counts as a failure). Paired comparisons (exact McNemar) on the same scene-command pairs.
PYTHONPATH=. python tools/faz10_grounding.py --rows results/faz10/kitchen_sgbm.jsonl [--vlm gemma3:latest qwen2.5vl:3b] [--text-only]"""
import argparse
import collections
import json
from math import comb, sqrt

from thinobj.language.commands import TIERS
from thinobj.language.grounders import OracleGrounder, ParserGrounder, RandomGrounder, VLMGrounder

p = argparse.ArgumentParser()
p.add_argument("--rows", default="results/faz10/kitchen_sgbm.jsonl")
p.add_argument("--vlm", nargs="*", default=["gemma3:latest"])
p.add_argument("--text-only", action="store_true", help="also run each VLM without the image")
p.add_argument("--out", default="results/faz10/grounding.json")
p.add_argument("--tables", default="results/faz10/grounding_tables.md")
a = p.parse_args()

rows = [json.loads(l) for l in open(a.rows)]
G = [RandomGrounder(), ParserGrounder()]
for m in a.vlm:
    G.append(VLMGrounder(m))
    if a.text_only:
        G.append(VLMGrounder(m, use_image=False))
G.append(OracleGrounder())

res = []                                                  # one record per (scene, tier, grounder)
for i, r in enumerate(rows):
    for t in TIERS:
        cmd = r["commands"][t]
        for g in G:
            ch = g.ground(cmd, r["objects"], r["image"], key=(r["kind"], r["seed"], t))
            ok = ch == r["target_id"]
            res.append(dict(kind=r["kind"], seed=r["seed"], tier=t, grounder=g.name, command=cmd, choice=ch, target=r["target_id"],
                            grounded=ok, exec_ok=bool(r["success"]) if r["success"] is not None else None,
                            e2e=(ok and bool(r["success"])) if r["success"] is not None else None))
    print(f"{i + 1}/{len(rows)} {r['kind']} {r['seed']} " + " ".join(
        f"{x['grounder']}={'+' if x['grounded'] else '-'}" for x in res[-len(G) * len(TIERS):][:len(G)]), flush=True)
json.dump(res, open(a.out, "w"), indent=0)


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * sqrt(ph * (1 - ph) / n + z * z / (4 * n * n)) / d
    return (100 * (c - h), 100 * (c + h))


def mcnemar(a_, b_):
    """exact two-sided p for paired booleans."""
    b = sum(1 for x, y in zip(a_, b_) if x and not y)
    c = sum(1 for x, y in zip(a_, b_) if y and not x)
    n = b + c
    if n == 0:
        return 1.0, b, c
    p = 2 * sum(comb(n, k) for k in range(0, min(b, c) + 1)) / 2 ** n
    return min(1.0, p), b, c


names = [g.name for g in G]
by = collections.defaultdict(list)
for x in res:
    by[(x["grounder"], x["tier"])].append(x)
    by[(x["grounder"], "all")].append(x)
L = [f"# Phase 10: grounding on language-commanded scenes ({len(rows)} scenes x {len(TIERS)} commands)\n"]
for metric, title in (("grounded", "Correct object (%)"), ("e2e", "End to end: correct object and picked up (%)")):
    if metric == "e2e" and rows[0]["success"] is None:
        continue
    L.append(f"\n## {title}\n\n| grounder | " + " | ".join(TIERS) + " | all |\n|---|" + "---|" * (len(TIERS) + 1))
    for n in names:
        cells = []
        for t in (*TIERS, "all"):
            v = [bool(x[metric]) for x in by[(n, t)]]
            lo, hi = wilson(sum(v), len(v))
            cells.append(f"{100 * sum(v) / len(v):.1f} ({sum(v)}/{len(v)}) [{lo:.0f}-{hi:.0f}]")
        L.append(f"| {n} | " + " | ".join(cells) + " |")
L.append("\n## Paired comparisons (correct object, exact McNemar; b = only the first right, c = only the second right)\n")
L.append("| comparison | tier | b | c | p |\n|---|---|---|---|---|")
vl = [n for n in names if n.startswith("vlm")]
for v in vl:
    for other in ["parser"] + [n for n in vl if n != v and n > v]:
        for t in (*TIERS, "all"):
            pv, b, c = mcnemar([x["grounded"] for x in by[(v, t)]], [x["grounded"] for x in by[(other, t)]])
            L.append(f"| {v} vs {other} | {t} | {b} | {c} | {pv:.3g} |")
L.append("\n## Correct object per target kind (all tiers)\n\n| grounder | " + " | ".join(sorted({r['kind'] for r in rows})) + " |\n|---|"
         + "---|" * len({r['kind'] for r in rows}))
for n in names:
    cells = []
    for k in sorted({r["kind"] for r in rows}):
        v = [x["grounded"] for x in by[(n, "all")] if x["kind"] == k]
        cells.append(f"{100 * sum(v) / len(v):.0f} ({sum(v)}/{len(v)})")
    L.append(f"| {n} | " + " | ".join(cells) + " |")
if rows[0]["success"] is not None:
    ex = [bool(r["success"]) for r in rows]
    L.append(f"\nRun on the target (the oracle's end-to-end ceiling): {sum(ex)}/{len(ex)} = {100 * sum(ex) / len(ex):.1f}%")
for g in G:
    if hasattr(g, "stats"):
        L.append(f"\n{g.name}: {g.stats}")
open(a.tables, "w").write("\n".join(L) + "\n")
print("\n".join(L))

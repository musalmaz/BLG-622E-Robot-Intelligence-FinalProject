#!/usr/bin/env python
"""Faz 8: result tables from results/faz8/<condition>/plan_*.jsonl -> results/faz8/tables.md (+ tables.csv).

Per condition: n, success with 95% Wilson CI, mean steps (20 Hz), corrections per episode, failure breakdown.
Ablations are compared with `full` on the SAME (shape, thickness, seed) episodes: exact McNemar test (two-sided binomial on the
discordant pairs). Per-thickness and per-shape success of every condition are listed too.
  python tools/faz8_table.py
"""
import csv
import glob
import json
import math
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent / "results" / "faz8"
ABL = [("full", "full system (noisy depth, learned monitor, recovery, grip 20 mm)"),
       ("no_recovery", "no correction (recovery off)"),
       ("no_torque", "joint torques hidden from the monitor"),
       ("no_width", "gripper opening hidden (monitor + grasp check)"),
       ("no_torque_width", "torques and gripper opening hidden"),
       ("monitor_rule", "rule-based monitor instead of learned"),
       ("planner_rule", "rule planner (shape -> strategy)"),
       ("planner_nogeom", "planner without measured shape (always `mid`)"),
       ("oracle", "perception: oracle, LEARNED monitor (monitor false alarms, see notes)"),
       ("sgbm", "perception: stereo SGBM"),
       ("sgbm_retrained", "perception: stereo SGBM, learned monitor RETRAINED on SGBM failure data (compare with `sgbm`)"),
       ("oracle_monrule", "perception: oracle, rule monitor"),
       ("oracle_monnone", "perception: oracle, no monitor/recovery"),
       ("open_loop", "BASELINE open loop: one measurement, push distance computed once, no re-measure/verify/grasp check/monitor/recovery"),
       ("open_loop_sgbm", "BASELINE open loop, SGBM stereo (compare with `sgbm`)"),
       ("slide_open", "BASELINE Slide-like: fixed 14 mm overhang, open loop, no monitor/recovery"),
       ("slide_verify", "BASELINE Slide-like: fixed 14 mm overhang, push verified, no monitor/recovery")]
GEN = [("gen_seen", "seen objects"), ("gen_unseen_instance", "unseen instances"),
       ("gen_unseen_class", "unseen classes (Painting, Cutting_Board)"), ("gen_knife", "knife (procedural)")]


def load(name):
    rows = {}
    for f in sorted(glob.glob(str(ROOT / name / "plan_*.jsonl"))):
        for line in open(f):
            r = json.loads(line)
            rows[(r["shape"], r["thickness_mm"], r["seed"])] = r
    return rows


def wilson(k, n, z=1.96):
    if n == 0:
        return float("nan"), float("nan")
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return c - h, c + h


def mcnemar(a, b):
    """a, b: dict key -> success. Returns (only_a, only_b, p) over the common keys."""
    keys = a.keys() & b.keys()
    x = sum(a[k] and not b[k] for k in keys)
    y = sum(b[k] and not a[k] for k in keys)
    n = x + y
    if n == 0:
        return x, y, 1.0
    p = min(1.0, 2 * sum(math.comb(n, i) for i in range(min(x, y) + 1)) / 2 ** n)
    return x, y, p


def fmt(k, n):
    lo, hi = wilson(k, n)
    return f"{k}/{n} = {100 * k / n:.1f}% [{100 * lo:.1f}, {100 * hi:.1f}]" if n else "-"


def dexdiff_section():
    """DexDiff-like scenarios (results/faz8/dexdiff/<scenario>): success per scenario x thickness x shape."""
    sc = ["basic", "empty", "broad", "surround"]
    data = {}
    for n in sc:
        rows = {}
        for f in sorted(glob.glob(str(ROOT / "dexdiff" / n / "plan_*.jsonl"))):
            for line in open(f):
                r = json.loads(line)
                rows[(r["shape"], r["thickness_mm"], r["seed"])] = r
        data[n] = rows
    if not any(data.values()):
        return []
    out = ["", "## DexDiff-like scenarios (full system, grip_20; success = held 4 cm above the table for 2 s)", "",
           "| scenario | n | success [95% CI] | 2 mm | 5 mm | 10 mm | box | disk |", "|---|---|---|---|---|---|---|---|"]
    for n in sc:
        d = data[n]
        if not d:
            continue
        k = sum(r["success"] for r in d.values())
        cells = []
        for t in (2, 5, 10):
            v = [r["success"] for r in d.values() if r["thickness_mm"] == t]
            cells.append(fmt(sum(v), len(v)))
        shp = []
        for s_ in ("box", "disk"):
            v = [r["success"] for r in d.values() if r["shape"] == s_]
            shp.append(fmt(sum(v), len(v)))
        out.append(f"| {n} | {len(d)} | {fmt(k, len(d))} | " + " | ".join(cells) + " | " + " | ".join(shp) + " |")
    out += ["", "Per scenario failure breakdown:", ""]
    for n in sc:
        if data[n]:
            c = Counter(str(r["result"]) for r in data[n].values() if not r["success"])
            out.append(f"- {n}: " + (", ".join(f"{k}: {v}" for k, v in c.most_common()) or "no failures"))
    out += dexdiff_baselines(data)
    base = {k: r["success"] for k, r in data["empty"].items()}
    out += ["", "Paired against `empty` (same shape, thickness, seed): only empty / only scenario / p", ""]
    for n in ("basic", "broad", "surround"):
        if data[n] and base:
            ok = {k: r["success"] for k, r in data[n].items()}
            out.append(f"- {n}: %d / %d / %.3f" % mcnemar(base, ok))
    return out


BASELINES = [("no_recovery", "grip_20, no recovery"), ("open_loop", "grip_20, open loop"),
             ("slide_verify", "Slide-like (fixed 14 mm), verified push"), ("slide_open", "Slide-like (fixed 14 mm), open loop")]


def dexdiff_baselines(full_data):
    """Baselines on the DexDiff-like scenarios: success per scenario x thickness, paired against the full system."""
    sc = ["basic", "empty", "broad", "surround"]
    allc = {"full": full_data}
    for name, _ in BASELINES:
        d = {}
        for n in sc:
            rows = {}
            for f in sorted(glob.glob(str(ROOT / f"dexdiff_{name}" / n / "plan_*.jsonl"))):
                for line in open(f):
                    r = json.loads(line)
                    rows[(r["shape"], r["thickness_mm"], r["seed"])] = r
            d[n] = rows
        if any(d.values()):
            allc[name] = d
    if len(allc) == 1:
        return []
    out = ["", "## DexDiff-like scenarios: baselines vs full system (success [95% CI]; p = exact McNemar vs full, same episodes)", "",
           "| scenario | condition | n | success [95% CI] | 2 mm | 5 mm | 10 mm | box | disk | only full / only cond / p |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for n in sc:
        full = {k: r["success"] for k, r in full_data[n].items()}
        for name in ["full"] + [b for b, _ in BASELINES if b in allc]:
            d = allc[name][n]
            if not d:
                continue
            k = sum(r["success"] for r in d.values())
            cells = [fmt(sum(r["success"] for r in d.values() if r["thickness_mm"] == t),
                         sum(1 for r in d.values() if r["thickness_mm"] == t)) for t in (2, 5, 10)]
            shp = [fmt(sum(r["success"] for r in d.values() if r["shape"] == s_),
                       sum(1 for r in d.values() if r["shape"] == s_)) for s_ in ("box", "disk")]
            cmp = "-" if name == "full" else "%d / %d / %.3f" % mcnemar(full, {kk: r["success"] for kk, r in d.items()})
            out.append(f"| {n} | {name} | {len(d)} | {fmt(k, len(d))} | " + " | ".join(cells) + " | " + " | ".join(shp) + f" | {cmp} |")
    return out


def stereo_section():
    """Stereo perception (FFS, SGBM) x planner {none grip_20, rule, vlm} x monitor {learned, rule} on the DexDiff-like scenarios
    (results/faz8/stereo/<perception>_<planner>_<monitor>/<scenario>, 20 episodes per cell, seeds 800000-800019).
    Reference = noisy-depth full system (dexdiff/, restricted to the same 20 seeds). Pairs are (scenario, shape, thickness, seed)."""
    sc = ["empty", "basic", "surround", "broad"]

    def rows_of(base, tag):
        d = {}
        for n in sc:
            for f in sorted(glob.glob(str(base / n / "plan_*.jsonl"))):
                for line in open(f):
                    r = json.loads(line)
                    if r["seed"] < 800020:
                        d[(n, r["shape"], r["thickness_mm"], r["seed"])] = r
        return d

    conds = {"noisy_depth/grip/learned (reference)": rows_of(ROOT / "dexdiff", "ref")}
    for per in ("ffs", "sgbm"):
        for pl in ("grip", "rule", "vlm"):
            for mon in ("learned", "rule"):
                d = rows_of(ROOT / "stereo" / f"{per}_{pl}_{mon}", "")
                if d:
                    conds[f"{per}/{pl}/{mon}"] = d
    if len(conds) == 1:
        return []
    d = rows_of(ROOT / "stereo" / "sgbm_grip_retrained", "")
    if d:
        conds["sgbm/grip/retrained"] = d
    d = rows_of(ROOT / "stereo" / "ffs_grip_sgbmmon", "")
    if d:
        conds["ffs/grip/sgbm-monitor"] = d
    ref = "noisy_depth/grip/learned (reference)"
    ok = lambda d: {k: r["success"] for k, r in d.items()}
    out = ["", "## Stereo perception (FFS, SGBM) x planner x monitor, DexDiff-like scenarios (20 episodes per cell; condition = perception/planner/monitor; grip = no planner, grip_20)", "",
           "| condition | n | pooled success [95% CI] | empty | basic | surround | broad | box | disk | only ref / only cond / p vs reference |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for name, d in conds.items():
        per_sc = [fmt(sum(r["success"] for k, r in d.items() if k[0] == n), sum(1 for k in d if k[0] == n)) for n in sc]
        shp = [fmt(sum(r["success"] for k, r in d.items() if k[1] == s_), sum(1 for k in d if k[1] == s_)) for s_ in ("box", "disk")]
        cmp = "-" if name == ref else "%d / %d / %.3f" % mcnemar(ok(conds[ref]), ok(d))
        out.append(f"| {name} | {len(d)} | {fmt(sum(r['success'] for r in d.values()), len(d))} | " + " | ".join(per_sc) + " | " + " | ".join(shp) + f" | {cmp} |")
    out += ["", "Paired contrasts (same episodes; only A / only B / exact McNemar p). Planner effect = same perception and monitor; perception effect = same planner and monitor.", "",
            "| contrast (A vs B) | n | A | B | only A / only B / p |", "|---|---|---|---|---|"]
    pairs = []
    for per in ("ffs", "sgbm"):
        for mon in ("learned", "rule"):
            pairs += [(f"{per}/rule/{mon}", f"{per}/grip/{mon}"), (f"{per}/vlm/{mon}", f"{per}/grip/{mon}"), (f"{per}/vlm/{mon}", f"{per}/rule/{mon}")]
        pairs += [(f"{per}/grip/rule", f"{per}/grip/learned")]              # monitor effect
    pairs += [("ffs/grip/sgbm-monitor", "ffs/grip/learned"), ("ffs/grip/sgbm-monitor", "ffs/grip/rule"), ("ffs/grip/sgbm-monitor", ref),
              ("sgbm/grip/retrained", "sgbm/grip/learned"), ("sgbm/grip/retrained", "sgbm/grip/rule"), ("sgbm/grip/retrained", ref),
              ("ffs/grip/learned", ref), ("sgbm/grip/learned", ref), ("sgbm/grip/learned", "ffs/grip/learned"),
              ("ffs/rule/learned", ref), ("sgbm/rule/learned", ref)]
    for a, b in pairs:
        if a in conds and b in conds:
            da, db = ok(conds[a]), ok(conds[b])
            common = da.keys() & db.keys()
            x, y, pv = mcnemar(da, db)
            out.append(f"| {a} vs {b} | {len(common)} | {fmt(sum(da[k] for k in common), len(common))} | {fmt(sum(db[k] for k in common), len(common))} | {x} / {y} / {pv:.3f} |")
    return out


def main():
    out, csv_rows = [], []
    data = {n: load(n) for n, _ in ABL + GEN}
    full = {k: r["success"] for k, r in data["full"].items()}

    out += ["# Faz 8 results", "", "Success = object held 4 cm above the table for 2 s. Intervals: 95% Wilson. "
            "p: exact McNemar test against `full` on identical (shape, thickness, seed) episodes.", ""]
    out += ["## Ablations", "", "| condition | n | success [95% CI] | vs full (only full / only cond / p) | steps | corrections/ep |",
            "|---|---|---|---|---|---|"]
    for name, desc in ABL:
        d = data[name]
        if not d:
            continue
        ok = {k: r["success"] for k, r in d.items()}
        k, n = sum(ok.values()), len(ok)
        cmp = "-" if name == "full" else "%d / %d / %.3f" % mcnemar(full, ok)
        steps = sum(r["steps"] for r in d.values()) / n
        corr = sum(len(r["log"]) for r in d.values()) / n
        out.append(f"| {name}: {desc} | {n} | {fmt(k, n)} | {cmp} | {steps:.0f} | {corr:.2f} |")
        csv_rows.append(dict(condition=name, n=n, success=k, rate=k / n, steps=steps, corrections=corr))

    out += ["", "## Ablations by thickness (success / n)", "", "| condition | " + " | ".join(f"{t} mm" for t in (2, 3, 5, 7, 10)) + " |",
            "|---|" + "---|" * 5]
    for name, _ in ABL:
        d = data[name]
        if d:
            cells = []
            for t in (2, 3, 5, 7, 10):
                v = [r["success"] for r in d.values() if r["thickness_mm"] == t]
                cells.append(f"{sum(v)}/{len(v)}")
            out.append(f"| {name} | " + " | ".join(cells) + " |")

    out += ["", "## Ablations by shape (success / n)", "", "| condition | box | disk |", "|---|---|---|"]
    for name, _ in ABL:
        d = data[name]
        if d:
            c = []
            for s in ("box", "disk"):
                v = [r["success"] for r in d.values() if r["shape"] == s]
                c.append(fmt(sum(v), len(v)))
            out.append(f"| {name} | {c[0]} | {c[1]} |")

    out += ["", "## Failure breakdown (episodes)", "", "| condition | failures | breakdown |", "|---|---|---|"]
    for name, _ in ABL + GEN:
        d = data[name]
        if d:
            c = Counter(str(r["result"]) for r in d.values() if not r["success"])
            out.append(f"| {name} | {sum(c.values())} | " + ", ".join(f"{k}: {v}" for k, v in c.most_common()) + " |")

    out += ["", "## Generalisation (full system, box shape, FlatLab pools)", "",
            "| pool | n | success [95% CI] | 2 mm | 3 mm | 5 mm | 7 mm | 10 mm |", "|---|---|---|---|---|---|---|---|"]
    for name, desc in GEN:
        d = data[name]
        if not d:
            continue
        k, n = sum(r["success"] for r in d.values()), len(d)
        cells = []
        for t in (2, 3, 5, 7, 10):
            v = [r["success"] for r in d.values() if r["thickness_mm"] == t]
            cells.append(f"{sum(v)}/{len(v)}")
        out.append(f"| {desc} | {n} | {fmt(k, n)} | " + " | ".join(cells) + " |")
        csv_rows.append(dict(condition=name, n=n, success=k, rate=k / n))
    seen = {k: r["success"] for k, r in data["gen_seen"].items()}
    for name, desc in GEN[1:]:
        if data[name] and seen:
            ok = {k: r["success"] for k, r in data[name].items()}
            k1, n1, k2, n2 = sum(seen.values()), len(seen), sum(ok.values()), len(ok)
            # unpaired (different objects): two-sided Fisher via normal approx is avoided; report the difference of rates only
            out.append(f"\n{desc}: {100 * k2 / n2:.1f}% vs seen {100 * k1 / n1:.1f}% (difference {100 * (k2 / n2 - k1 / n1):+.1f} points; unpaired)")

    out += dexdiff_section()
    out += stereo_section()
    (ROOT / "tables.md").write_text("\n".join(out) + "\n")
    keys = sorted({k for r in csv_rows for k in r})
    with open(ROOT / "tables.csv", "w", newline="") as f:
        w = csv.DictWriter(f, keys)
        w.writeheader()
        w.writerows(csv_rows)
    print("\n".join(out))


if __name__ == "__main__":
    main()

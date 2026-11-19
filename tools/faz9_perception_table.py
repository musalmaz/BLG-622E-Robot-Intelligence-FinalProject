"""Phase 9.2: summary of results/faz9/perception/<source>.jsonl. Per (scene, shape, source): measurement success, classification and
edge-blocked accuracy, median and 95th percentile absolute errors. With the Phase 3-8 pipeline on the flat objects for comparison."""
import collections
import glob
import json

import numpy as np


def stat(v):
    v = np.abs([x for x in v if x is not None])
    return "–" if len(v) == 0 else f"{np.median(v):.1f} / {np.percentile(v, 95):.1f}"


rows = [json.loads(l) for f in sorted(glob.glob("results/faz9/perception/*.jsonl")) for l in open(f)]
by = collections.defaultdict(list)
for r in rows:
    by[(r["source"], r["scene"], r["shape"])].append(r)
print("| kaynak | sahne | şekil | n | ölçüm | sınıf | kenar engeli | konum mm | h_e mm | yön ° | L mm |")
print("|---|---|---|---|---|---|---|---|---|---|---|")
for (src, sc, sh), rs in sorted(by.items()):
    ok = [r for r in rs if r["ok"]]
    ang = [r.get("axis_err_deg") if r.get("axis_err_deg") is not None else r.get("yaw_err_deg") for r in ok]
    print(f"| {src} | {sc} | {sh} | {len(rs)} | {len(ok)}/{len(rs)} | {sum(r['class_ok'] for r in ok)}/{len(ok)} | "
          f"{sum(r['blocked_ok'] for r in ok)}/{len(ok)} | {stat([r['pos_err_mm'] for r in ok])} | {stat([r['h_e_err_mm'] for r in ok])} | "
          f"{stat(ang)} | {stat([r['L_err_mm'] for r in ok])} |")
print("\nFlat objects, Phase 3-8 pipeline (perceive_depth) on the same scenes:")
print("| kaynak | şekil | n | ölçüm | şekil doğru | konum mm | h_e mm | yön ° | L mm |")
print("|---|---|---|---|---|---|---|---|---|")
for (src, sc, sh), rs in sorted(by.items()):
    old = [r for r in rs if r.get("old_ok")]
    if not any("old_ok" in r for r in rs):
        continue
    print(f"| {src} | {sh} | {len(rs)} | {len(old)}/{len(rs)} | {sum(r['old_class_ok'] for r in old)}/{len(old)} | "
          f"{stat([r['old_pos_err_mm'] for r in old])} | {stat([r['old_h_e_err_mm'] for r in old])} | "
          f"{stat([r['old_yaw_err_deg'] for r in old])} | {stat([r['old_L_err_mm'] for r in old])} |")
errs = collections.Counter((r["source"], r["scene"], r.get("error", "")[:40]) for r in rows if not r["ok"])
if errs:
    print("\nmeasurement failures:", dict(errs))

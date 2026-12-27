#!/usr/bin/env python3
"""Front end from rgb (tools/vision_front.py) against the simulator masks on isaac/capture_scenes.py images.
  ~/musa_work/robometer/env/bin/python tools/vision_front_eval.py results/isaac/vision"""
import collections
import glob
import json
import os
import sys
import time

import numpy as np
from PIL import Image, ImageDraw
from vision_front import Front

root = sys.argv[1]
F, R = Front(), []        # cloth or rigid is not scored here: isaac/run_e2e.py --vision --classify-only
for d in sorted(glob.glob(root + "/*/rows.jsonl")):
    for r in map(json.loads, open(d)):
        z = np.load(f"{os.path.dirname(d)}/{r['i']}.npz")
        t = time.time()
        o = F(z["left"])
        r["s"] = time.time() - t
        m, g = o["obj"], z["obj_l"]
        want = "pen_holder" if r["family"] == "pen" else "object"
        r.update(cls=o["cls"], word=o["word"], score=round(o["score"], 2), cls_ok=o["cls"] == want, iou=float((m & g).sum() / max((m | g).sum(), 1)))
        if o["fix"] is not None:
            r["fix_iou"] = float((o["fix"] & z["fix_l"]).sum() / max((o["fix"] | z["fix_l"]).sum(), 1))
        R.append(r)
        im = z["left"].copy()
        im[m] = im[m] // 2 + np.array([0, 127, 0], np.uint8)
        im[m ^ g] = [255, 0, 0]
        im = Image.fromarray(im)
        ImageDraw.Draw(im).text((8, 8), f"{r['asset'].split('/')[-1]} -> {o['cls']} '{o['word']}' {r['score']} IoU {r['iou']:.2f}", fill=(255, 255, 0))
        r["im"] = im
for fam in sorted({r["family"] for r in R}):
    X = [r for r in R if r["family"] == fam]
    i = np.array([r["iou"] for r in X])
    print(f"{fam:6s} n {len(X):3d} class right {np.mean([r['cls_ok'] for r in X]):.0%} | mask IoU median {np.median(i):.3f}, >0.9: {(i > .9).mean():.0%}, >0.8: {(i > .8).mean():.0%}, <0.5 (wrong object): {(i < .5).mean():.0%}"
          + (f" | mug IoU {np.median([r.get('fix_iou', 0) for r in X]):.3f}" if fam == "pen" else ""), collections.Counter(r["cls"] for r in X))
print("time per image", round(float(np.median([r["s"] for r in R])), 3), "s")
R.sort(key=lambda r: (r["cls_ok"], r["iou"]))
S = Image.new("RGB", (4 * 480, 4 * 360))
for k, r in enumerate(R[:12] + R[-4:]):
    S.paste(r["im"].resize((480, 360)), (k % 4 * 480, k // 4 * 360))
S.save(root + "/worst.png")
json.dump([{k: v for k, v in r.items() if k != "im"} for r in R], open(root + "/front_eval.json", "w"))

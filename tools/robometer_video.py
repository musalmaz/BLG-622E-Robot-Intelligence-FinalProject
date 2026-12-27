#!/usr/bin/env python3
"""Robometer on full episode videos (collect_learn.py --video): does it recognise a failure when it happens / at the end?
  ~/musa_work/robometer/env/bin/python tools/robometer_video.py <dir with s*/rows.jsonl and v/*.mp4> [--every 2.0]
One frame every --every s of simulated time (videos are 20 fps, one frame per control step) plus the last frame. The model is causal, so
the output at a frame uses the past only. Scores -> <dir>/robometer.jsonl; AUC of failure, 95 % CI bootstrap over episodes."""
import argparse
import glob
import json
import os
import subprocess
import time

import numpy as np
from PIL import Image

p = argparse.ArgumentParser()
p.add_argument("dir")
p.add_argument("--every", type=float, default=2.0)
p.add_argument("--max-frames", type=int, default=32)
p.add_argument("--task", default="Push the flat object over the edge of the table, then grasp it and lift it up")
a = p.parse_args()
out = os.path.join(a.dir, "robometer.jsonl")
done = {json.loads(l)["v"] for l in open(out)} if os.path.exists(out) else set()
R = {}
for f in glob.glob(a.dir + "/s*/rows.jsonl"):
    for r in map(json.loads, open(f)):
        R[f"{r['seed']}_{r['thickness_mm']:.0f}.mp4"] = r
todo = [v for v in sorted(R) if v not in done and os.path.exists(f"{a.dir}/v/{v}")]
if todo:
    import torch
    from robometer_model import Robometer
    m = Robometer("cuda", torch.bfloat16)
    with open(out, "a") as fo:
        for v in todo:
            W, H = 640, 352
            raw = subprocess.run(["ffmpeg", "-loglevel", "error", "-i", f"{a.dir}/v/{v}", "-vf", f"scale={W}:{H}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                                 capture_output=True, check=True).stdout
            X = np.frombuffer(raw, np.uint8).reshape(-1, H, W, 3)
            step = max(int(a.every * 20), int(np.ceil(len(X) / (a.max_frames - 1))))
            ix = sorted({*range(0, len(X), step), len(X) - 1})
            t = time.time()
            pr, su = m([Image.fromarray(X[i]) for i in ix], a.task)
            fo.write(json.dumps(dict(v=v, t=[i / 20 for i in ix], progress=pr, success_p=su, s=round(time.time() - t, 3), success=R[v]["success"], result=R[v]["result"], stage=R[v].get("stage"))) + "\n")
            fo.flush()
E_ = [json.loads(l) for l in open(out)]
y = np.array([not e["success"] for e in E_])


def auc(y, s):
    a_, b = s[y][:, None], s[~y][None]
    return float((a_ > b).mean() + .5 * (a_ == b).mean())


def ci(s, m=None):
    i = np.arange(len(y)) if m is None else np.flatnonzero(m)
    g = np.random.default_rng(0)
    v = [auc(y[j], s[j]) for j in (g.choice(i, len(i)) for _ in range(1000)) if 0 < y[j].sum() < len(j)]
    return f"{auc(y[i], s[i]):.3f} [{np.percentile(v, 2.5):.3f}, {np.percentile(v, 97.5):.3f}]"


last = np.array([e["success_p"][-1] for e in E_])
lp = np.array([e["progress"][-1] for e in E_])
print(f"{len(E_)} episodes, {y.sum()} failed; {np.median([e['s'] for e in E_]):.2f} s per video, {np.median([len(e['t']) for e in E_]):.0f} frames")
print("END OF EPISODE  low success p AUC", ci(-last), "| low progress AUC", ci(-lp), "| progress drop from its maximum AUC", ci(np.array([max(e["progress"]) - e["progress"][-1] for e in E_])))
for th in (.5, .2):
    print(f"  says success (p > {th}): successes {(last[~y] > th).mean():.0%}, failures {(last[y] > th).mean():.0%}")
for T in (10, 15, 20, 25):
    k = [max(i for i, t in enumerate(e["t"]) if t <= T) for e in E_]
    m = np.array([e["t"][-1] > T for e in E_])                        # still running at T
    if (m & y).sum() >= 8:
        print(f"AT {T} s ({(m & y).sum()} later failures, {(m & ~y).sum()} successes still running): low progress AUC", ci(-np.array([e["progress"][j] for e, j in zip(E_, k)]), m),
              "| low success p AUC", ci(-np.array([e["success_p"][j] for e, j in zip(E_, k)]), m))
for r in sorted({e["result"] for e in E_}):
    i = [n for n, e in enumerate(E_) if e["result"] == r]
    print(f"  {r:28s} n {len(i):3d} final success p median {np.median(last[i]):.2f}, progress {np.median(lp[i]):.2f}")

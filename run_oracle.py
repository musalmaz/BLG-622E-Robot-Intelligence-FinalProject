#!/usr/bin/env python
"""Faz 2: oracle sistemi calistir ve her kalinlikta basari oranini olc.

  python run_oracle.py                         # 2/5/10 mm, kutu+disk, 10 tohum
  python run_oracle.py --thickness 5 --shape box --n 5 --video
  python run_oracle.py --live --thickness 5     # robosuite penceresinde izle
"""
import argparse
import os
import time

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--thickness", type=float, nargs="*", default=[2, 5, 10])
p.add_argument("--shape", nargs="*", default=["box", "disk"])
p.add_argument("--n", type=int, default=10)
p.add_argument("--seed0", type=int, default=0)
p.add_argument("--video", action="store_true")
p.add_argument("--live", action="store_true")
p.add_argument("--config", default="configs/oracle.yaml")
p.add_argument("--out", default="results/faz2_oracle.json")
p.add_argument("overrides", nargs="*")
a = p.parse_args()
if not a.live:
    os.environ.setdefault("MUJOCO_GL", "egl")

from thinobj.config import load_config
from thinobj.control.oracle import run_oracle_episode
from thinobj.experiments.runner import make_env
from thinobj.logger import RunLogger

rows = []
for th in a.thickness:
    for sh in a.shape:
        cfg = load_config(a.config, [f"env.thin.thickness_mm={th}", f"env.thin.shape={sh}",
                                     f"log.video_camera=frontview", f"log.video={'true' if a.video else 'false'}",
                                     f"name=oracle_{sh}_{th:g}mm"] + a.overrides)
        env = make_env(cfg, render=a.live)
        logger = RunLogger(cfg) if a.video else None
        res = []
        for i in range(a.n):
            seed = a.seed0 + i
            if logger:
                logger.start_episode(i, seed)
            r = run_oracle_episode(env, cfg, logger, seed)
            if logger:
                logger.end_episode(**{k: v for k, v in r.items() if isinstance(v, (int, float, str, bool))})
            res.append(r)
            print(f"  {sh:4s} {th:g} mm seed {seed}: {'OK ' if r['success'] else 'FAIL'} {r['result']}  ({r['steps']} steps)", flush=True)
        env.close()
        if logger:
            logger.close()
        k = sum(r["success"] for r in res)
        rows.append((sh, th, k, len(res)))
        fails = [(r.get('seed'), r['result']) for r in res if not r['success']]
        if fails:
            print('  failed:', fails)
def wilson(k, n, z=1.96):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return max(0, c - h), min(1, c + h)


print("\nSUMMARY (oracle success rate, 95% Wilson confidence interval)")
import json
out = []
for sh, th, k, n in rows:
    lo, hi = wilson(k, n)
    print(f"  {sh:4s} {th:g} mm: {k}/{n} = {100*k/n:.0f}%  [{100*lo:.0f}-{100*hi:.0f}%]")
    out.append(dict(shape=sh, thickness_mm=th, success=k, n=n, ci_lo=lo, ci_hi=hi))
os.makedirs("results", exist_ok=True)
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
json.dump(out, open(a.out, "w"), indent=1)
print("saved:", a.out)

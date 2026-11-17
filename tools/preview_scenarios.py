#!/usr/bin/env python
"""Preview of the DexDiff-like scenarios (PNG contact sheet): PYTHONPATH=. python tools/preview_scenarios.py --out results/faz8/dexdiff_preview"""
import argparse
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import numpy as np
from PIL import Image, ImageDraw
from thinobj.config import load_config
from thinobj.env.scenarios import SCENARIOS, override
from thinobj.experiments.runner import make_env

p = argparse.ArgumentParser()
p.add_argument("--out", default="results/faz8/dexdiff_preview")
p.add_argument("--thickness", type=float, default=5)
p.add_argument("--seeds", type=int, nargs="+", default=[1, 2])
a = p.parse_args()
os.makedirs(a.out, exist_ok=True)
rows = []
for sc in SCENARIOS:
    tiles = []
    for seed in a.seeds:
        cfg = load_config("configs/oracle.yaml", override(sc) + [f"env.thin.thickness_mm={a.thickness}", "env.thin.shape=box"])
        env = make_env(cfg); env.reseed(seed); env.reset()
        m, d = env.sim.model._model, env.sim.data._data
        r = mujoco.Renderer(m, 480, 640)
        cam = mujoco.MjvCamera()
        cam.lookat[:] = [0.0, 0.12, env.table_z]; cam.distance, cam.azimuth, cam.elevation = 0.95, 90, -62
        r.update_scene(d, camera=cam)
        t = Image.fromarray(r.render()).resize((480, 360))
        pos = d.xpos[env.cube_body_id]
        ImageDraw.Draw(t).text((6, 6), f"{sc} seed {seed}  obj y={pos[1]:.3f}  edge y={env.table_full_size[1] / 2:.2f}", fill=(255, 255, 0))
        tiles.append(np.array(t))
        r.close(); env.close()
    rows.append(np.concatenate(tiles, 1))
Image.fromarray(np.concatenate(rows, 0)).save(f"{a.out}/contact_sheet.png")
print("saved", f"{a.out}/contact_sheet.png")

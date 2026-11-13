#!/usr/bin/env python
"""Scene preview (PNG): close-up per asset + one contact sheet. Examples:
  PYTHONPATH=. python tools/preview_scene.py --assets Book1 Book2 Magazine/Magazine1 --out results/flatlab_preview
  PYTHONPATH=. python tools/preview_scene.py --all --out results/flatlab_preview"""
import argparse
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import numpy as np
from PIL import Image, ImageDraw
from thinobj.config import load_config
from thinobj.env.thin_lift import asset_pool
from thinobj.experiments.runner import make_env

p = argparse.ArgumentParser()
p.add_argument("--out", default="results/flatlab_preview")
p.add_argument("--assets", nargs="*", default=[])
p.add_argument("--all", action="store_true", help="every converted asset")
p.add_argument("--config", default="configs/oracle.yaml")
p.add_argument("--thickness", type=float, default=5)
p.add_argument("overrides", nargs="*")
a = p.parse_args()
names = asset_pool([]) if a.all else a.assets
os.makedirs(a.out, exist_ok=True)
tiles = []
for n in names:
    cfg = load_config(a.config, a.overrides + ["env.thin.object_style=flatlab", f"env.thin.object_pool=[{n}]", "env.thin.shape=box",
                                               f"env.thin.thickness_mm={a.thickness}"])
    env = make_env(cfg); env.reseed(1); env.reset()
    m, d = env.sim.model._model, env.sim.data._data
    r = mujoco.Renderer(m, 480, 640)
    cam = mujoco.MjvCamera()
    cam.lookat[:] = d.xpos[env.cube_body_id]; cam.distance, cam.azimuth, cam.elevation = 0.30, 120, -50
    r.update_scene(d, camera=cam)
    img = Image.fromarray(r.render())
    img.save(f"{a.out}/{n.replace('/', '_')}_close.png")
    t = img.resize((320, 240)); ImageDraw.Draw(t).text((6, 6), f"{n}  half={env.obj_info['radius']:.3f}", fill=(255, 255, 0))
    tiles.append(np.array(t))
    r.close(); env.close()
    print("asset", n, "done", flush=True)
if tiles:
    cols = 4
    rows = (len(tiles) + cols - 1) // cols
    sheet = np.zeros((rows * 240, cols * 320, 3), np.uint8)
    for i, t in enumerate(tiles):
        sheet[(i // cols) * 240:(i // cols + 1) * 240, (i % cols) * 320:(i % cols + 1) * 320] = t
    Image.fromarray(sheet).save(f"{a.out}/contact_sheet.png")
    print("sheet:", f"{a.out}/contact_sheet.png")

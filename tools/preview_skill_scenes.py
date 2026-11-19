#!/usr/bin/env python
"""Phase 9.1: preview + settle check of the skill scenes (thinobj/env/scenarios.py SKILL_SCENES).
For each scene and seed: reset, hold the arm still for `--settle` steps, report the object's motion and height above its support, and
render a close-up. PYTHONPATH=. python tools/preview_skill_scenes.py --out results/faz9/scenes"""
import argparse
import json
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import numpy as np
from PIL import Image, ImageDraw
from thinobj.config import load_config
from thinobj.env.scenarios import SKILL_SCENES, scene_override
from thinobj.experiments.runner import make_env

p = argparse.ArgumentParser()
p.add_argument("--out", default="results/faz9/scenes")
p.add_argument("--seeds", type=int, nargs="+", default=[1, 2, 3])
p.add_argument("--scenes", nargs="+", default=list(SKILL_SCENES))
p.add_argument("--settle", type=int, default=40, help="steps (20 Hz) with a zero action")
a = p.parse_args()
os.makedirs(a.out, exist_ok=True)
rows, report = [], []
for sc in a.scenes:
    tiles = []
    th = SKILL_SCENES[sc][2][len(SKILL_SCENES[sc][2]) // 2]
    for seed in a.seeds:
        cfg = load_config("configs/final.yaml", scene_override(sc) + [f"env.thin.thickness_mm={th}"])
        env = make_env(cfg)
        env.reseed(seed)
        env.reset()
        d0 = env.sim.data.body_xpos[env.cube_body_id].copy()
        h0 = env.object_height()
        vmax = 0.0
        for _ in range(a.settle):
            env.step(np.zeros(env.action_dim))
            vmax = max(vmax, float(np.linalg.norm(env.sim.data.cvel[env.cube_body_id][3:])))
        d1 = env.sim.data.body_xpos[env.cube_body_id]
        vend = float(np.linalg.norm(env.sim.data.cvel[env.cube_body_id]))
        if hasattr(env, "holder_center"):                       # tilt after settling (the pen leans on the inner wall)
            R = env.sim.data.body_xmat[env.cube_body_id].reshape(3, 3)
            env.obj_info["tilt_settled_deg"] = float(np.degrees(np.arccos(np.clip(abs(R[2, 2]), 0, 1))))
            env.obj_info["inside_holder"] = bool(np.linalg.norm(d1[:2] - env.holder_center) < env.thin.holder_inner_radius + 0.03)
        info = {k: (round(v, 4) if isinstance(v, float) else v) for k, v in env.obj_info.items()}
        rec = dict(scene=sc, seed=seed, thickness_mm=th, drift_mm=float(np.linalg.norm(d1 - d0) * 1e3), height0_mm=h0 * 1e3,
                   height_mm=env.object_height() * 1e3, vmax=vmax, v_end=vend, edge_dist=env.edge_distance(), obj=info,
                   walls=sorted(getattr(env, "wall_info", {}))[:1] and len(env.wall_info))
        report.append(rec)
        print(json.dumps(rec), flush=True)
        m, dd = env.sim.model._model, env.sim.data._data
        r = mujoco.Renderer(m, 480, 640)
        cam = mujoco.MjvCamera()
        cam.lookat[:] = [d1[0], d1[1], env.table_z + 0.03]
        cam.distance, cam.azimuth, cam.elevation = 0.45, 60, -35
        r.update_scene(dd, camera=cam)
        t = Image.fromarray(r.render()).resize((480, 360))
        ImageDraw.Draw(t).text((6, 6), f"{sc} seed {seed} h_e={info.get('h_e', th / 1e3)} drift={rec['drift_mm']:.1f}mm "
                               f"h={rec['height_mm']:.1f}mm", fill=(255, 255, 0))
        tiles.append(np.array(t))
        r.close()
        env.close()
    rows.append(np.concatenate(tiles, 1))
Image.fromarray(np.concatenate(rows, 0)).save(f"{a.out}/contact_sheet.png")
json.dump(report, open(f"{a.out}/settle.json", "w"), indent=1)
print("saved", f"{a.out}/contact_sheet.png")

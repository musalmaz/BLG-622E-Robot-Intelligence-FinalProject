#!/usr/bin/env python
"""Still images of the objects added after the report: GSO pool assets, deformable sheets (stiffness sweep, 4 cm over the table edge),
the cloth (skill G) and the 20 mm box in the wall scene (thick wall lean). CPU rendering (osmesa) by default.
  PYTHONPATH=. python tools/render_new_objects.py -> results/gallery/*.png + results/gallery/montage.png"""
import os
os.environ.setdefault("MUJOCO_GL", "osmesa")
os.environ.setdefault("PYOPENGL_PLATFORM", os.environ["MUJOCO_GL"])
import mujoco
import numpy as np
from PIL import Image, ImageDraw

from thinobj.config import load_config
from thinobj.env.scenarios import scene_override
from thinobj.experiments.runner import make_env

OUT = "results/gallery"
os.makedirs(OUT, exist_ok=True)
W, H = 480, 360


def shot(env, lookat, dist, azim, elev, name, label):
    m, d = env.sim.model._model, env.sim.data._data
    r = mujoco.Renderer(m, H, W)
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = lookat, dist, azim, elev
    r.update_scene(d, camera=cam)
    img = Image.fromarray(r.render())
    r.close()
    ImageDraw.Draw(img).text((8, 8), label, fill=(255, 255, 255))
    img.save(f"{OUT}/{name}.png")
    return img


def env_for(ov, seed=1):
    cfg = load_config("configs/final.yaml", ov)
    env = make_env(cfg)
    env.reseed(seed)
    env.reset()
    return env


def settle(env, n=40):
    for _ in range(n):
        env.step(np.zeros(env.action_dim))


imgs = []
for name in ["Melissa_Doug_Chunky_Puzzle_Vehicles", "Nintendo_2DS_Crimson_Red", "HP_1800_Tablet_8GB_7", "Beyonc_Life_is_But_a_Dream_DVD",
             "Pokmon_X_Nintendo_3DS_Game", "Google_Cardboard_Original_package"]:
    env = env_for(["env.thin.object_style=flatlab", f"env.thin.object_pool=[gso/{name}]", "env.thin.shape=box", "env.thin.thickness_mm=10"])
    settle(env, 10)
    p = env.sim.data.body_xpos[env.cube_body_id].copy()
    imgs.append(shot(env, p, 0.30, 150, -40, f"gso_{name}", f"GSO: {name[:40]}"))
    env.close()

for k in ["0", "1e-2", "1e-3", "1e-4"]:
    env = env_for(["env.thin.object_style=plain", "env.thin.shape=box", "env.thin.thickness_mm=2", f"env.thin.bend_stiffness={k}",
                   "env.thin.box_half_xy=[0.03,0.042]", "env.thin.size_scale_range=[1,1]", "env.thin.yaw_range_deg=[0,0]"])
    jn = env.thin_obj.joints[0]
    q = env.sim.data.get_joint_qpos(jn).copy()
    q[1] = env.table_full_size[1] / 2 + 0.042 - 0.044                 # 4 cm over the free edge
    env.sim.data.set_joint_qpos(jn, q)
    env.sim.forward()
    settle(env, 60)
    p = env.sim.data.body_xpos[env.cube_body_id].copy()
    imgs.append(shot(env, p + [0, 0.03, -0.01], 0.28, 0, -5, f"bend_{k}", f"deformable sheet 2 mm, k={k} N m/rad, 4 cm overhang"))
    env.close()

env = env_for(["env.thin.cloth=true"], seed=3)
settle(env, 30)
from thinobj.env.cloth import vertices
imgs.append(shot(env, vertices(env).mean(0), 0.45, 130, -45, "cloth", "cloth (skill G): 17 cm, 20 g, flex grid 15x15"))
env.close()

env = env_for(scene_override("wide_drawer") + ["env.thin.thickness_mm=20", "env.thin.yaw_range_deg=[0,0]"])
settle(env, 10)
p = env.sim.data.body_xpos[env.cube_body_id].copy()
imgs.append(shot(env, p, 0.45, 60, -30, "thick_wall", "20 mm box in the wall scene (thick wall lean)"))
env.close()

cols = 4
rows = (len(imgs) + cols - 1) // cols
mont = Image.new("RGB", (cols * W, rows * H))
for i, im in enumerate(imgs):
    mont.paste(im, ((i % cols) * W, (i // cols) * H))
mont.save(f"{OUT}/montage.png")
print("saved", len(imgs), "images to", OUT)

#!/usr/bin/env python
"""Faz 1 gosterimi: robot nesneyi kenara dogru elle itiyor.

  python demo_push.py                       # robosuite penceresinde canli izle
  python demo_push.py --thickness 2 --shape disk --seed 3
  python demo_push.py --video runs/itme.mp4  # pencere yok, video kaydeder
"""
import argparse
import os
import time

import numpy as np

from thinobj.config import load_config
from thinobj.env.utils import goto
from thinobj.experiments.runner import make_env

p = argparse.ArgumentParser()
p.add_argument("--thickness", type=float, default=5)
p.add_argument("--shape", default="box", choices=["box", "disk", "random"])
p.add_argument("--seed", type=int, default=1)
p.add_argument("--camera", default="frontview", help="frontview|agentview|sideview|birdview")
p.add_argument("--video", default=None, help="verilirse pencere acilmaz, mp4 yazilir")
p.add_argument("--texture", action="store_true", help="stereo dokusunu ac (varsayilan: duz masa, daha net)")
a = p.parse_args()

if a.video:
    os.environ["MUJOCO_GL"] = "egl"
live = a.video is None
cfg = load_config("configs/default.yaml", [
    f"env.thin.thickness_mm={a.thickness}", f"env.thin.shape={a.shape}",
    f"env.thin.table_texture={'true' if a.texture else 'false'}",
    f"log.video_camera={a.camera}", "env.camera_names=[stereo_left]"])
env = make_env(cfg, render=live)
env.reseed(a.seed)
obs = env.reset()
env._last_obs = obs

writer = None
if a.video:
    import imageio
    os.makedirs(os.path.dirname(a.video) or ".", exist_ok=True)
    writer = imageio.get_writer(a.video, fps=20)

_step = env.step
def step(action):
    out = _step(action)
    if live:
        env.render()
        time.sleep(1 / 20)  # gercek zamanli
    else:
        writer.append_data(env.sim.render(camera_name=a.camera, width=640, height=480)[::-1])
    return out
env.step = step

if live:
    env.render()
    time.sleep(1.5)
o0 = obs["cube_pos"].copy()
r = env.obj_info["radius"]
print("nesne:", {k: round(v, 4) if isinstance(v, float) else v for k, v in env.obj_info.items()})
s = o0 + [0, -(r + 0.03), 0]
s[2] = 0.83
goto(env, s)                                   # nesnenin arkasina git
s[2] = 0.807
goto(env, s, tol=0.0015, max_steps=120)        # masa seviyesine in
goto(env, s + [0, 0.10, 0], tol=0.002, max_steps=60)  # kenara dogru it
for _ in range(30):
    env.step(np.r_[np.zeros(env.action_dim - 1), 1.0])
o1 = env.sim.data.body_xpos[env.cube_body_id]
print(f"kayma: {1000*(o1[1]-o0[1]):.0f} mm, kenara kalan mesafe: {1000*env.edge_distance():.0f} mm")
if writer:
    writer.close()
    print("kaydedildi:", a.video)

#!/usr/bin/env python
"""Faz 1 gosterimi: robot nesneyi kenara dogru elle itiyor.

  python demo_push.py                       # robosuite penceresinde canli izle
  python demo_push.py --thickness 2 --shape disk --seed 3
  python demo_push.py --video runs/itme.mp4  # pencere yok, video kaydeder
  python demo_push.py --stereo               # ek pencerede canli sol|sag stereo goruntu
  python demo_push.py --camera stereo_left   # robosuite penceresini dogrudan stereo kameraya al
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
p.add_argument("--stereo", action="store_true", help="canli sol|sag stereo penceresi (dokulu masa)")
a = p.parse_args()

if a.video:
    os.environ["MUJOCO_GL"] = "egl"
live = a.video is None
cfg = load_config("configs/default.yaml", [
    f"env.thin.thickness_mm={a.thickness}", f"env.thin.shape={a.shape}",
    f"env.thin.table_texture={'true' if (a.texture or a.stereo) else 'false'}",
    f"log.video_camera={a.camera}", "env.camera_names=[stereo_left, stereo_right]",
    "env.camera_height=360", "env.camera_width=480"])
env = make_env(cfg, render=live)
env.reseed(a.seed)
obs = env.reset()
env._last_obs = obs

writer = None
if a.video:
    import imageio
    os.makedirs(os.path.dirname(a.video) or ".", exist_ok=True)
    writer = imageio.get_writer(a.video, fps=20)

def show_stereo(obs):
    import cv2
    img = np.concatenate([obs["stereo_left_image"], obs["stereo_right_image"]], axis=1)[::-1]
    img = cv2.cvtColor(np.ascontiguousarray(img), cv2.COLOR_RGB2BGR)
    for txt, x in (("SOL", 10), ("SAG", img.shape[1] // 2 + 10)):
        cv2.putText(img, txt, (x, 25), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    cv2.imshow("stereo (sol | sag)", img)
    cv2.waitKey(1)


_step = env.step
def step(action):
    out = _step(action)
    if a.stereo:
        show_stereo(out[0])
    if live:
        env.render()
        time.sleep(1 / 20)  # gercek zamanli
    else:
        writer.append_data(env.sim.render(camera_name=a.camera, width=640, height=480)[::-1])
    return out
env.step = step

if a.stereo:
    show_stereo(obs)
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

#!/usr/bin/env python
"""Skill C (edge slide + pinch) in Isaac Sim with the oracle object state.

  python isaac/run_skill_c.py --n 30 --thickness 5
  python isaac/run_skill_c.py --n 2 --video results/isaac/videos/c_5mm_seed{seed}.mp4
"""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=10)
p.add_argument("--seed0", type=int, default=0)
p.add_argument("--thickness", type=float, default=5.0)
p.add_argument("--shape", default="box", choices=["box", "disk"])
p.add_argument("--pool", default="", help="FlatLab pool: seen | unseen_instance | unseen_class | disk, or Cat/Name,Cat/Name")
p.add_argument("--out", default="results/isaac/skill_c_oracle.json")
p.add_argument("--video", default="", help="mp4 path per episode, {seed} is replaced (renders every control step: slower)")
p.add_argument("--video_res", default="960x540")
p.add_argument("--set", nargs="*", default=[], help="Cfg overrides, e.g. k_null=0 push_height=0.011")
a = p.parse_args()

os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})

import numpy as np  # noqa: E402

from skill_c import Cfg, ThinEdgeEnv, run_episode  # noqa: E402


def wilson(k, n, z=1.96):
    if n == 0:
        return 0.0, 0.0
    p_ = k / n
    d = 1 + z * z / n
    c = (p_ + z * z / (2 * n)) / d
    h = z * np.sqrt(p_ * (1 - p_) / n + z * z / (4 * n * n)) / d
    return max(0.0, c - h), min(1.0, c + h)


POOLS = {   # thinobj/env/pools.py (MuJoCo FlatLab runs) + the FlatLab Disk category for the disk shape
    "seen": [f"Book/Book{i}" for i in range(1, 5)] + [f"Magazine/Magazine{i}" for i in range(1, 6)]
            + [f"Photo_Album/Photo_Album{i}" for i in range(1, 4)],
    "unseen_instance": ["Book/Book5", "Magazine/Magazine6", "Photo_Album/Photo_Album4"],
    "unseen_class": [f"Painting/Painting{i}" for i in range(1, 5)] + [f"Cutting_Board/Cutting_Board{i}" for i in range(1, 7)],
    "disk": [f"Disk/Disk{i}" for i in range(1, 7)],
}
pool = tuple(POOLS[a.pool] if a.pool in POOLS else [x for x in a.pool.split(",") if x])
cfg = Cfg(thickness_mm=a.thickness, shape=a.shape, object_pool=pool)
for kv in a.set:
    k, v = kv.split("=", 1)
    setattr(cfg, k, type(getattr(cfg, k))(float(v)) if isinstance(getattr(cfg, k), (int, float)) else v)
print("[skill_c] overrides", a.set, flush=True)
env = ThinEdgeEnv(cfg)
on_step = None
if a.video:
    import subprocess

    import omni.replicator.core as rep

    W, H = (int(v) for v in a.video_res.split("x"))
    import omni.usd
    from pxr import Gf, UsdGeom, UsdLux

    stage = omni.usd.get_context().get_stage()
    UsdLux.DomeLight.Define(stage, "/World/Dome").CreateIntensityAttr(800)
    sun = UsdLux.DistantLight.Define(stage, "/World/Sun")
    sun.CreateIntensityAttr(2500)
    UsdGeom.Xformable(sun).AddRotateXYZOp().Set(Gf.Vec3f(-45, 20, 0))
    cam = UsdGeom.Camera.Define(stage, "/World/VideoCam")
    cam.CreateFocalLengthAttr(18.0)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))   # USD default near plane is 1 m: clipped the arm and table
    eye, target = Gf.Vec3d(1.0, 1.05, 1.45), Gf.Vec3d(0.0, 0.30, 0.85)        # diagonal view from the robot side, across the +y edge
    view = Gf.Matrix4d().SetLookAt(eye, target, Gf.Vec3d(0, 0, 1))
    UsdGeom.Xformable(cam).AddTransformOp().Set(view.GetInverse())
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach([rep.create.render_product("/World/VideoCam", (W, H))])
    env.reset(a.seed0)
    for _ in range(120):                       # let the renderer stream in the robot's materials (else the first frames are black)
        env.world.render()
    env.render = True
    writer = {}

    def on_step(e):
        img = rgb.get_data()
        if img is not None and getattr(img, "size", 0):
            writer["p"].stdin.write(np.ascontiguousarray(img[..., :3]).tobytes())

    def open_video(seed):
        path = a.video.format(seed=seed)
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        writer["path"] = path
        writer["p"] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                        "-r", "20", "-i", "-", "-pix_fmt", "yuv420p", "-vcodec", "libx264", path], stdin=subprocess.PIPE)

    def close_video():
        writer["p"].stdin.close()
        writer["p"].wait()
        print("[skill_c] video", writer["path"], flush=True)
rows = []
t0 = time.time()
for i in range(a.n):
    seed = a.seed0 + i
    t_ep = time.time()
    if a.video:
        open_video(seed)
    r = run_episode(env, seed, on_step=on_step)
    if a.video:
        close_video()
    rows.append(r)
    r["wall_s"] = time.time() - t_ep
    print(f"[skill_c] {r['shape']} {r.get('asset') or ''} {a.thickness:g} mm seed {seed}: {'OK ' if r['success'] else 'FAIL'} {r['result']} "
          f"({r['steps']} steps, overhang {r.get('overhang', float('nan')) * 1000:.1f} mm, "
          f"width {r.get('grip_width', float('nan')) * 1000:.1f} mm, F_table {r['f_table_peak']:.0f} N, "
          f"F_other {r['f_other_peak']:.0f} N, {r['wall_s']:.1f} s wall)", flush=True)
k = sum(r["success"] for r in rows)
lo, hi = wilson(k, len(rows))
sim_s = sum(r["steps"] for r in rows) / cfg.control_hz
wall_s = sum(r["wall_s"] for r in rows)
print(f"[skill_c] SPEED sim {sim_s:.0f} s / wall {wall_s:.0f} s = {sim_s / wall_s:.2f}x real time "
      f"({wall_s / len(rows):.1f} s per episode)", flush=True)
print(f"[skill_c] SUMMARY {a.shape} {a.thickness:g} mm: {k}/{len(rows)} = {100 * k / len(rows):.0f}% "
      f"[95% Wilson {100 * lo:.0f}-{100 * hi:.0f}%], {time.time() - t0:.0f} s", flush=True)
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
json.dump(dict(shape=a.shape, thickness_mm=a.thickness, sim_s=sim_s, wall_s=wall_s, success=k, n=len(rows), ci_lo=lo, ci_hi=hi, episodes=rows), open(a.out, "w"), indent=1,
          default=float)
print("[skill_c] saved", a.out, flush=True)
app.close()

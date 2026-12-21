#!/usr/bin/env python
"""End-to-end runs (isaac/e2e.py): scene perception -> applicability -> fixed-priority selector -> skill + closed loop.

One Isaac process per scene family (the families need different worlds: the pen holder scene raises the robot mount, the cloth
scene runs GPU deformables):
  flat : FlatLab seen_flat + disk_flat objects, thickness --thickness, C scene placement (3-9 cm from the free edge)
  plate: the 5 FlatLab plates, near lip 3-50 mm inside the free edge (rim_lift range and the push_rim range)
  pen  : 5 SimReady pens in a SimReady mug
  cloth: 5 FlatLab cloths
Rows appended to <out>.jsonl (resumable).
  python isaac/run_e2e.py --family flat --n 10 --out results/isaac/e2e/flat
--force edge_slide: the only-C baseline (C run on every scene, whatever the selector says).
"""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--family", required=True, choices=["flat", "plate", "pen", "cloth"])
p.add_argument("--n", type=int, default=10)
p.add_argument("--seed0", type=int, default=930000)
p.add_argument("--thickness", type=float, nargs="*", default=[2, 5, 7, 10, 12], help="flat family (mm)")
p.add_argument("--force", default=None)
p.add_argument("--order", default="isaac", choices=["formulation", "isaac", "learned", "learned_flat"], help="selector priority (isaac/e2e.py ORDERS)")
p.add_argument("--pool", default=None, help="flat family: object pool from run_pools.POOLS (default seen_flat + disk_flat)")
p.add_argument("--policy", default=None, help="learned orders: L model (default e2e.L_POLICY)")
p.add_argument("--classify-only", action="store_true", help="reset + scene class only (classifier check, no skill)")
p.add_argument("--out", required=True)
p.add_argument("--video", default="", help="mp4 path, {obj} {t} {seed} replaced")
p.add_argument("--max-videos", type=int, default=2)
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

import skills_ab as S  # noqa: E402
from perception import StereoRig, StereoSetup, texture_table  # noqa: E402
from run_pools import POOLS  # noqa: E402
from skill_c import Cfg  # noqa: E402

if a.family == "flat":
    objects = list(POOLS[a.pool]) if a.pool else list(POOLS["seen_flat"] + POOLS["disk_flat"])
    cfg = Cfg(object_pool=tuple(objects))
    env = S.SkillEnv(cfg, "flat")
    thick = a.thickness
elif a.family == "plate":
    S.PUSH_EDGE_GAP = (0.003, 0.050)
    objects = list(S.PLATE_OBJECTS)
    cfg = Cfg(object_pool=tuple(objects))
    env = S.SkillEnv(cfg, "plate_push")
    thick = [0]
elif a.family == "pen":
    import skill_pen  # noqa: E402
    objects = list(skill_pen.PEN_OBJECTS)
    cfg = Cfg(object_pool=tuple(objects))
    env = skill_pen.PenEnv(cfg)
    thick = [0]
else:
    import skill_cloth  # noqa: E402
    objects = list(skill_cloth.CLOTH_OBJECTS)
    cfg = Cfg(object_pool=tuple(objects))
    env = skill_cloth.ClothEnv(cfg)
    thick = [0]
import e2e  # noqa: E402
if a.policy:
    e2e.L_POLICY = a.policy

env.cfg.thickness_mm = float(thick[0]) if thick[0] else env.cfg.thickness_mm
env.reset(a.seed0, objects[0])
texture_table(env)
cam = skill_pen.TOP_CAM if a.family == "pen" else {}
rig = StereoRig(env, StereoSetup(dome=500.0, footprint="topray", **cam))
for _ in range(60):
    env.world.render()

on_step, writer = None, {}
if a.video:
    import subprocess

    import omni.replicator.core as rep
    import omni.usd
    from pxr import Gf, UsdGeom

    W, H = 960, 540
    stage = omni.usd.get_context().get_stage()
    vc = UsdGeom.Camera.Define(stage, "/World/VideoCam")
    vc.CreateFocalLengthAttr(18.0)
    vc.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))
    view = Gf.Matrix4d().SetLookAt(Gf.Vec3d(1.0, 1.05, 1.45), Gf.Vec3d(0.0, 0.30, 0.85), Gf.Vec3d(0, 0, 1))
    UsdGeom.Xformable(vc).AddTransformOp().Set(view.GetInverse())
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach([rep.create.render_product("/World/VideoCam", (W, H))])
    for _ in range(120):
        env.world.render()

    def on_step(_x):
        if "p" not in writer:
            return
        img = rgb.get_data()
        if img is not None and getattr(img, "size", 0):
            writer["p"].stdin.write(np.ascontiguousarray(img[..., :3]).tobytes())

TRUE_CLASS = {"flat": "flat", "plate": "plate", "pen": "pen_holder", "cloth": "cloth"}[a.family]
print(f"[e2e] family {a.family} force {a.force} objects {objects} thick {thick}", flush=True)
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
path = a.out + ".jsonl"
done = set()
if os.path.exists(path):
    for line in open(path):
        if line.strip():
            r = json.loads(line)
            done.add((r["asset"], r["thickness_mm"], r["seed"]))
t0, nv, rows = time.time(), 0, []
for t in thick:
    if t:
        env.cfg.thickness_mm = float(t)
    for i in range(a.n):
        for obj in objects:
            seed = a.seed0 + i
            if (obj, t, seed) in done:
                continue
            w0 = time.time()
            rec = bool(a.video) and nv < a.max_videos
            if rec:
                env.render = True
                vpath = a.video.format(obj=obj.split("/")[-1], t=f"{t:g}", seed=seed)
                os.makedirs(os.path.dirname(vpath) or ".", exist_ok=True)
                writer["p"] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                                                f"{W}x{H}", "-r", "20", "-i", "-", "-pix_fmt", "yuv420p", "-vcodec", "libx264", vpath],
                                               stdin=subprocess.PIPE)
            r = e2e.run_e2e_episode(env, rig, seed, obj, on_step=on_step if rec else None, force=a.force,
                                     order=a.order, classify_only=a.classify_only)
            if rec:
                writer.pop("p").stdin.close()
                env.render = False
                nv += 1
            r.update(family=a.family, true_class=TRUE_CLASS, thickness_mm=t, force=a.force, wall_s=time.time() - w0)
            with open(path, "a") as f:
                f.write(json.dumps(r, default=float) + "\n")
            rows.append(r)
            print(f"[e2e] {a.family} {obj:28s} {t:g} mm seed {seed}: {'OK  ' if r['success'] else 'FAIL'} class {r['pred_class']:10s} "
                  f"-> {str(r['selected']):14s} {r['result']:28s} not applicable: {r.get('reasons')} {r['wall_s']:.1f}s", flush=True)
allr = [json.loads(l) for l in open(path) if l.strip()]
k = sum(r["success"] for r in allr)
print(f"[e2e] SUMMARY {a.family} force {a.force}: {k}/{len(allr)} = {100 * k / max(len(allr), 1):.1f}%, this run {len(rows)} in "
      f"{time.time() - t0:.0f} s", flush=True)
app.close()

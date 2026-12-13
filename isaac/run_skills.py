#!/usr/bin/env python
"""Isaac runs of the Phase 9 skills A (direct pinch) and rim lift on FlatLab objects (isaac/skills_ab.py), as docs/faz9_notlar.md 9.3/9.6.

Episodes = objects x thicknesses (pinch) x n seeds; rows appended to <out>.jsonl (resumable).
  python isaac/run_skills.py --skill direct_pinch --cond nominal --n 5 --out results/isaac/skills/pinch_nominal
Conditions: nominal (closed loop, no injected error) | perturb_open (first grasp moved by --offset mm, no recovery) |
perturb_loop (same error, closed loop: re-measure, re-check, restart; 2 retries).
"""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--skill", required=True, choices=["direct_pinch", "rim_lift", "push_rim", "cloth_pinch", "axial_extract"])
p.add_argument("--cond", default="nominal", choices=["nominal", "perturb_open", "perturb_loop"])
p.add_argument("--objects", nargs="*", default=None)
p.add_argument("--thickness", type=float, nargs="*", default=[7, 10], help="pinch scene only (mm)")
p.add_argument("--n", type=int, default=5)
p.add_argument("--seed0", type=int, default=990000)
p.add_argument("--offset", type=float, default=None, help="mm; default 50 (pinch) / 25 (plates) / 60 (cloth) / 20 (pen holder)")
p.add_argument("--perception", default="sgbm", choices=["sgbm", "oracle"])
p.add_argument("--set", nargs="*", default=[], help="skill_c Cfg overrides k=v")
p.add_argument("--skp", nargs="*", default=[], help="skills_ab module constants k=v (tuning), e.g. INSERT=0.02")
p.add_argument("--out", required=True)
p.add_argument("--video", default="", help="mp4 path, {obj} {t} {seed} replaced")
p.add_argument("--max-videos", type=int, default=1000)
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

from perception import StereoRig, StereoSetup, texture_table  # noqa: E402
from skill_c import Cfg  # noqa: E402
from skills_ab import PINCH_OBJECTS, PLATE_OBJECTS, SkillEnv, run_skill_episode  # noqa: E402

import skills_ab  # noqa: E402

for kv in a.skp:
    k, v = kv.split("=", 1)
    assert hasattr(skills_ab, k), k
    setattr(skills_ab, k, float(v))
scene = {"rim_lift": "plate", "push_rim": "plate_push", "cloth_pinch": "cloth", "axial_extract": "pen"}.get(a.skill, "pinch")
if scene == "cloth":
    import skill_cloth  # noqa: E402
if scene == "pen":
    import skill_pen  # noqa: E402
objects = a.objects or list(skill_cloth.CLOTH_OBJECTS if scene == "cloth" else skill_pen.PEN_OBJECTS if scene == "pen" else PLATE_OBJECTS if scene != "pinch" else PINCH_OBJECTS)
thick = a.thickness if scene == "pinch" else [0]
offset = (a.offset if a.offset is not None else {"pinch": 50.0, "cloth": 60.0, "pen": 20.0}.get(scene, 25.0)) if a.cond != "nominal" else 0.0
cfg = Cfg(object_pool=tuple(objects))
for kv in a.set:
    k, v = kv.split("=", 1)
    cur = getattr(cfg, k)
    setattr(cfg, k, type(cur)(float(v)) if isinstance(cur, (int, float)) and not isinstance(cur, bool) else v)
env = skill_cloth.ClothEnv(cfg) if scene == "cloth" else skill_pen.PenEnv(cfg) if scene == "pen" else SkillEnv(cfg, scene)
env.reset(a.seed0, objects[0])
texture_table(env)
rig = StereoRig(env, StereoSetup(dome=500.0, footprint="topray", **(skill_pen.TOP_CAM if scene == "pen" else {})))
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
    cam = UsdGeom.Camera.Define(stage, "/World/VideoCam")
    cam.CreateFocalLengthAttr(18.0)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))
    view = Gf.Matrix4d().SetLookAt(Gf.Vec3d(1.0, 1.05, 1.45), Gf.Vec3d(0.0, 0.30, 0.85), Gf.Vec3d(0, 0, 1))
    UsdGeom.Xformable(cam).AddTransformOp().Set(view.GetInverse())
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach([rep.create.render_product("/World/VideoCam", (W, H))])
    for _ in range(120):
        env.world.render()

    def on_step(_env):
        if "p" not in writer:
            return
        img = rgb.get_data()
        if img is not None and getattr(img, "size", 0):
            writer["p"].stdin.write(np.ascontiguousarray(img[..., :3]).tobytes())

print(f"[sk] skill {a.skill} cond {a.cond} offset {offset} mm perception {a.perception} objects {objects} thick {thick} "
      f"set {a.set} skp {a.skp}", flush=True)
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
    env.cfg.thickness_mm = float(t)
    for i in range(a.n):
        for obj in objects:
            seed = a.seed0 + i
            if (obj, t, seed) in done:
                continue
            w0 = time.time()
            rec = a.video and nv < a.max_videos
            if rec:
                env.render = True
                vpath = a.video.format(obj=obj.split("/")[-1], t=f"{t:g}", seed=seed)
                os.makedirs(os.path.dirname(vpath) or ".", exist_ok=True)
                writer["p"] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                                                f"{W}x{H}", "-r", "20", "-i", "-", "-pix_fmt", "yuv420p", "-vcodec", "libx264", vpath],
                                               stdin=subprocess.PIPE)
            r = run_skill_episode(env, rig, a.skill, seed, obj, perception=a.perception, recovery=a.cond != "perturb_open",
                                  offset_mm=offset, on_step=on_step)
            if rec:
                writer.pop("p").stdin.close()
                env.render = False
                nv += 1
            r.update(thickness_mm=t, cond=a.cond, offset_mm=offset, wall_s=time.time() - w0)
            with open(path, "a") as f:
                f.write(json.dumps(r, default=float) + "\n")
            rows.append(r)
            fe = r["feat_err"] or {}
            print(f"[sk] {a.skill} {a.cond} {obj:22s} {t:g} mm seed {seed}: {'OK  ' if r['success'] else 'FAIL'} {r['result']:28s} "
                  f"retries={r['retries']} log={[(l['source'], l['reason']) for l in r['log']]} "
                  f"perc pos {fe.get('pos_mm', float('nan')):.1f} mm h {fe.get('h_mm', float('nan')):+.1f} mm "
                  f"grip {1000 * r.get('grip_width', float('nan')):.1f} mm steps={r['steps']} {r['wall_s']:.1f}s", flush=True)
allr = [json.loads(l) for l in open(path) if l.strip()]
k = sum(r["success"] for r in allr)
print(f"[sk] SUMMARY {a.skill} {a.cond}: {k}/{len(allr)} = {100 * k / max(len(allr), 1):.1f}%, this run {len(rows)} in "
      f"{time.time() - t0:.0f} s", flush=True)
app.close()

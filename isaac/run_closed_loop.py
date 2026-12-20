#!/usr/bin/env python
"""Roadmap I4: final system conditions on FlatLab objects, as docs/faz8_nihai_sistem.md (seeds 900000+, 2 pools x 5 thicknesses).

Per-episode rows are appended to <out>.jsonl (resumable: finished (pool, thickness, seed) are skipped).
  python isaac/run_closed_loop.py --cond rule --n 50 --out results/isaac/i4/rule
"""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--cond", required=True, choices=["open_loop", "no_recovery", "fsm", "rule", "learned"])
p.add_argument("--n", type=int, default=50)
p.add_argument("--seed0", type=int, default=900000)
p.add_argument("--thickness", type=float, nargs="*", default=[2, 3, 5, 7, 10])
p.add_argument("--pools", nargs="*", default=["seen_flat", "disk_flat"])
p.add_argument("--out", required=True, help="path without extension")
p.add_argument("--perception", default="sgbm", choices=["sgbm", "oracle"])
p.add_argument("--set", nargs="*", default=[], help="skill_c Cfg overrides k=v")
p.add_argument("--cl", nargs="*", default=[], help="ClCfg overrides k=v (floats/ints)")
p.add_argument("--dome", type=float, default=500.0, help="ambient dome light (arm shadow made the table texture black after the push)")
p.add_argument("--footprint", default="topray", choices=["height", "ray", "topray"])
p.add_argument("--video", default="", help="mp4 path, {pool} {t} {seed} replaced")
p.add_argument("--max-videos", type=int, default=0, help="record only this many episodes per (pool, thickness) (0 = all)")
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

from closed_loop import make_cl, run_episode  # noqa: E402
from perception import StereoRig, texture_table  # noqa: E402
from skill_c import Cfg, ThinEdgeEnv  # noqa: E402

from run_pools import POOLS  # noqa: E402,F401

cfg = Cfg(object_pool=POOLS[a.pools[0]])
for kv in a.set:
    k, v = kv.split("=", 1)
    cur = getattr(cfg, k)
    setattr(cfg, k, type(cur)(float(v)) if isinstance(cur, (int, float)) and not isinstance(cur, bool) else
            (v.lower() == "true" if isinstance(cur, bool) else v))
env = ThinEdgeEnv(cfg)
env.reset(a.seed0)
texture_table(env)
from perception import StereoSetup  # noqa: E402
rig = StereoRig(env, StereoSetup(dome=a.dome, footprint=a.footprint))
for _ in range(60):
    env.world.render()
cl = make_cl(a.cond, perception=a.perception, **{k: (v if isinstance(getattr(__import__("closed_loop").ClCfg(), k), str) else type(getattr(__import__("closed_loop").ClCfg(), k))(float(v))) for k, v in (kv.split("=", 1) for kv in a.cl)})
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

    def on_step(fsm):
        img = rgb.get_data()
        if img is not None and getattr(img, "size", 0):
            writer["p"].stdin.write(np.ascontiguousarray(img[..., :3]).tobytes())
print(f"[i4] cond {a.cond} perception {a.perception} dome {a.dome} footprint {a.footprint} overrides {a.set} cl {a.cl}", flush=True)

os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
path = a.out + ".jsonl"
done = set()
if os.path.exists(path):
    for line in open(path):
        if line.strip():
            r = json.loads(line)
            done.add((r["pool"], r["thickness_mm"], r["seed"]))
rows, t0 = [], time.time()
for pool in a.pools:
    for t in a.thickness:
        env.cfg.object_pool, env.cfg.thickness_mm = POOLS[pool], float(t)
        for i in range(a.n):
            seed = a.seed0 + i
            if (pool, t, seed) in done:
                continue
            w0 = time.time()
            rec = bool(a.video) and (a.max_videos <= 0 or i < a.max_videos)
            env.render = rec                      # render every step only while recording (all episodes rendered: 3x slower)
            if rec:
                vpath = a.video.format(pool=pool, t=f"{t:g}", seed=seed)
                os.makedirs(os.path.dirname(vpath) or ".", exist_ok=True)
                writer["p"] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                                                "-s", f"{W}x{H}", "-r", "20", "-i", "-", "-pix_fmt", "yuv420p", "-vcodec",
                                                "libx264", vpath], stdin=subprocess.PIPE)
            r = run_episode(env, rig, cl, seed, on_step=on_step if rec else None)
            if rec:
                writer["p"].stdin.close()
                writer["p"].wait()
            r.update(pool=pool, thickness_mm=t, cond=a.cond, wall_s=time.time() - w0)
            with open(path, "a") as f:
                f.write(json.dumps(r, default=float) + "\n")
            rows.append(r)
            print(f"[i4] {a.cond} {pool} {r['asset']:24s} {t:g} mm seed {seed}: {'OK  ' if r['success'] else 'FAIL'} "
                  f"{r['result']:28s} corr={r['n_corrections']} alarms={r['n_alarms']}/{r['alarm_steps']} push_att={r.get('push_attempts', '-')} "
                  f"verify={1000 * r.get('verify_depth', np.nan):.1f}/{1000 * r.get('overhang_goal', np.nan):.1f} mm "
                  f"thick_err={r['p_thick_err_mm'] if r['p_thick_err_mm'] is None else round(r['p_thick_err_mm'], 2)} "
                  f"steps={r['steps']} {r['wall_s']:.1f}s", flush=True)
allr = [json.loads(l) for l in open(path) if l.strip()]
k = sum(r["success"] for r in allr)
print(f"[i4] SUMMARY {a.cond}: {k}/{len(allr)} = {100 * k / max(len(allr), 1):.1f}%, this run {len(rows)} episodes in "
      f"{time.time() - t0:.0f} s", flush=True)
app.close()

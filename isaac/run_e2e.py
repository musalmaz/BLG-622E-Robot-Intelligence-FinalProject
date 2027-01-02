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
import faulthandler
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--family", required=True, choices=["flat", "plate", "pen", "cloth", "flatlab"], help="flatlab: isaac/flatlab_bench.py")
p.add_argument("--n", type=int, default=10)
p.add_argument("--seed0", type=int, default=930000)
p.add_argument("--spread", action="store_true", help="another seed (placement) for every object, not one per round of all objects")
p.add_argument("--thickness", type=float, nargs="*", default=[2, 5, 7, 10, 12], help="flat family (mm)")
p.add_argument("--force", default=None)
p.add_argument("--order", default="isaac", choices=["formulation", "isaac", "learned", "learned_flat"], help="selector priority (isaac/e2e.py ORDERS)")
p.add_argument("--pool", default=None, help="flat family: object pool from run_pools.POOLS (default seen_flat + disk_flat)")
p.add_argument("--policy", default=None, help="learned orders: L model (default e2e.L_POLICY)")
p.add_argument("--round-q", default=None, help="learned orders: round-level model, e.g. data/learn/round.pt (default e2e.L_ROUND)")
p.add_argument("--classify-only", action="store_true", help="reset + scene class only (classifier check, no skill)")
p.add_argument("--vision", action="store_true", help="masks and scene class from the cameras: start tools/vision_server.py first")
p.add_argument("--noise", default="", help="comma list of isaac/real_noise.py KINDS: errors of a real cell, new for every episode")
p.add_argument("--f-table-max", type=float, default=0, help="N, safety stop on the robot-table force (0 = Cfg: 40)")
p.add_argument("--pos-iters", type=int, default=None, help="PhysX position iterations of the object (0 = PhysX default 4)")
p.add_argument("--physics-hz", type=int, default=None, help="default Cfg: 480; --pos-iters 0 --physics-hz 240: the physics before v5, 255 and 240: v5")
p.add_argument("--locate", default="scene", choices=["scene", "vlm", "detector"], help="--vision, who finds the object: scene = a VLM names and boxes all on the table, the detector only as reserve; vlm = the VLM only the object; detector = the fixed word list (all tests before 2027)")
p.add_argument("--select", default="vlm", choices=["vlm", "rule"], help="--vision: the skill is chosen by a VLM (tools/vlm_select.py, ollama running) or by the rule (all tests before 2027)")
p.add_argument("--blind", action="store_true", help="--vision: the skills get 'unknown' for everything only the simulator knows (robot_cell.RobotCell)")
p.add_argument("--press-max", type=float, default=40.0, help="L: force limit (N) of the press-drag, 0 = off")
p.add_argument("--objects", nargs="*", default=None, help="these objects instead of the family's (plate: e.g. SR/dishware_plate_a02)")
p.add_argument("--command", default="", help="--vision: what the user says, e.g. 'pick up the {name}' (name: the object's class); given to the VLM with its questions")
p.add_argument("--only", nargs="*", default=None, help="run only these objects; the seeds stay those of the whole pool")
p.add_argument("--wall-h", type=float, default=None, help="cm: height of the walls of --scene wall/closed (6)")
p.add_argument("--pinch-h-min", type=float, default=None, help="mm: skill A also on objects this thin (its rule: 7 mm, short ones less)")
p.add_argument("--scene", default="", choices=["", "wall", "closed", "far", "tray"], help="flat: surroundings without a usable near edge (isaac/edgeless.py)")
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
from run_pools import POOLS, class_name  # noqa: E402
from skill_c import Cfg  # noqa: E402

phys = {k: v for k, v in (('obj_pos_iters', a.pos_iters), ('physics_hz', a.physics_hz)) if v is not None}
if a.family == "flat":
    objects = list(POOLS[a.pool]) if a.pool else list(POOLS["seen_flat"] + POOLS["disk_flat"])
    cfg = Cfg(object_pool=tuple(objects), **phys)
    Env = S.SkillEnv
    if a.scene:
        import edgeless
        if a.wall_h is not None:
            edgeless.WALL_H = a.wall_h / 100
        Env = edgeless.make(Env, a.scene)
    env = Env(cfg, "flat")
    thick = a.thickness
elif a.family == "plate":
    S.PUSH_EDGE_GAP = (0.003, 0.050)
    objects = a.objects or list(S.PLATE_OBJECTS)
    cfg = Cfg(object_pool=tuple(objects), **phys)
    env = S.SkillEnv(cfg, "plate_push")
    thick = [0]
elif a.family == "pen":
    import skill_pen  # noqa: E402
    objects = list(skill_pen.PEN_OBJECTS)
    cfg = Cfg(object_pool=tuple(objects), **phys)
    env = skill_pen.PenEnv(cfg)
    thick = [0]
elif a.family == "flatlab":
    import flatlab_bench  # noqa: E402
    objects = a.objects or list(flatlab_bench.BENCH_OBJECTS)
    cfg = Cfg(object_pool=tuple(objects), **phys)
    env = flatlab_bench.BenchEnv(cfg)
    thick = [0]
else:
    import skill_cloth  # noqa: E402
    objects = list(skill_cloth.CLOTH_OBJECTS)
    cfg = Cfg(object_pool=tuple(objects), **phys)
    env = skill_cloth.ClothEnv(cfg)
    thick = [0]
if a.f_table_max:
    cfg.f_table_max = a.f_table_max
import e2e  # noqa: E402
import skill_learn  # noqa: E402
skill_learn.PRESS_MAX_N = a.press_max
if a.pinch_h_min is not None:
    S.H_MIN_SHORT, S.H_MIN_FLAT = (), a.pinch_h_min / 1000
if a.policy:
    e2e.L_POLICY = a.policy
if a.round_q is not None:
    e2e.L_ROUND = a.round_q

env.cfg.thickness_mm = float(thick[0]) if thick[0] else env.cfg.thickness_mm
env.reset(a.seed0, objects[0])
texture_table(env)
cam = skill_pen.TOP_CAM if a.family == "pen" else {}
rig = StereoRig(env, StereoSetup(dome=500.0, footprint="topray", **cam))
for _ in range(60):
    env.world.render()
noise = None
if a.noise:
    import real_noise
    noise = real_noise.Noise(env, rig, a.noise.split(","))
if a.vision:
    import vision_client
    vision_client.LOCATE, vision_client.SELECT = a.locate.replace("detector", ""), a.select
    vision_client.attach(rig)
    e2e.VISION = env.SENSORS = True
real_success = env.success
if a.blind:
    import sys

    from robot_cell import RobotCell
    assert a.vision
    SCORING, asked = ("_score", "_check_safety", "reset", "object_state", "object_height", "pen_z"), {}

    def unknown(name):
        true, none = getattr(env, name), getattr(RobotCell, name)

        def f(*x):
            who = sys._getframe(1).f_code.co_name
            if who in SCORING:
                return true(*x)
            asked[f"{who}: {name}"] = asked.get(f"{who}: {name}", 0) + 1
            return none(env, *x)
        return f
    for k in ("object_state", "object_height", "object_tilt", "object_force", "contact_forces", "pen_z", "success"):
        setattr(env, k, unknown(k))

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

TRUE_CLASS = {"flat": "flat", "plate": "plate", "pen": "pen_holder", "cloth": "cloth", "flatlab": "cloth"}[a.family]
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
            seed = a.seed0 + (i * len(objects) + objects.index(obj) if a.spread else i)
            if (obj, t, seed) in done or (a.only and obj not in a.only):
                continue
            w0 = time.time()
            said = a.command.format(name=class_name(obj))
            if a.vision:
                vision_client.COMMAND = said
            faulthandler.dump_traceback_later(1500, exit=True)       # endless episode (e2e_vision/test_v1); cloth with retries takes over 400 s at 480 Hz
            rec = bool(a.video) and nv < a.max_videos
            if rec:
                env.render = True
                vpath = a.video.format(obj=obj.split("/")[-1], t=f"{t:g}", seed=seed)
                os.makedirs(os.path.dirname(vpath) or ".", exist_ok=True)
                writer["p"] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s",
                                                f"{W}x{H}", "-r", "20", "-i", "-", "-pix_fmt", "yuv420p", "-vcodec", "libx264", vpath],
                                               stdin=subprocess.PIPE)
            drawn = noise.draw(seed * 1000 + objects.index(obj)) if noise else None
            if noise and "scene" in noise.kinds:
                for _ in range(30):                              # the table texture loads in the background
                    env.world.render()
            r = e2e.run_e2e_episode(env, rig, seed, obj, on_step=on_step if rec else None, force=a.force,
                                     order=a.order, classify_only=a.classify_only)
            if rec:
                writer.pop("p").stdin.close()
                env.render = False
                nv += 1
            if drawn:
                r["noise"] = drawn
            if a.blind:
                r["success"] = bool(real_success())
                r["result"] = "success" if r["success"] else "fail:hold" if r["result"] == "success" else r["result"]
            if a.scene:
                r.update(scene=a.scene, max_height=env.max_height, lift_line=env.lift_line(), picked=env.max_height > env.lift_line())
            r.update(command=said, family=a.family, true_class=TRUE_CLASS, thickness_mm=t, force=a.force, wall_s=time.time() - w0)
            with open(path, "a") as f:
                f.write(json.dumps(r, default=float) + "\n")
            rows.append(r)
            print(f"[e2e] {a.family} {obj:28s} {t:g} mm seed {seed}: {'OK  ' if r['success'] else 'FAIL'} class {r['pred_class']:10s} "
                  f"-> {str(r['selected']):14s} {r['result']:28s} not applicable: {r.get('reasons')} {r['wall_s']:.1f}s", flush=True)
faulthandler.cancel_dump_traceback_later()
allr = [json.loads(l) for l in open(path) if l.strip()]
k = sum(r["success"] for r in allr)
print(f"[e2e] SUMMARY {a.family} force {a.force}: {k}/{len(allr)} = {100 * k / max(len(allr), 1):.1f}%, this run {len(rows)} in "
      f"{time.time() - t0:.0f} s", flush=True)
if a.blind:
    print("[e2e] BLIND: answered 'unknown' to", asked, flush=True)
app.close()

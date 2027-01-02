#!/usr/bin/env python
"""A DROID policy (pi0.5-DROID, isaac/droid_robot.py) on our scenes: same objects, placements (seeds), object physics and success criterion as
isaac/run_e2e.py --spread. Different, as the policy was trained on it: robot hand (Robotiq 2F-85), cameras (side and wrist), base at table height, 15 Hz,
room background. The policy gets the object's name; our system does not. No force limits here.
  python isaac/run_vla.py --family flat --pool rigid_all --thickness 5 --n 1 --seed0 1004300 --objects Book/Book1 --out results/isaac/pi05/flat
"""
import argparse
import json
import os
import subprocess
import time

p = argparse.ArgumentParser()
p.add_argument("--family", required=True, choices=["flat", "plate", "pen", "cloth", "flatlab"])
p.add_argument("--n", type=int, default=1)
p.add_argument("--seed0", type=int, required=True)
p.add_argument("--thickness", type=float, default=5, help="flat (mm)")
p.add_argument("--pool", default="rigid_all", help="flat: pool that fixes the seed of each object")
p.add_argument("--objects", nargs="*", default=None, help="only these; the seeds stay those of the whole pool")
p.add_argument("--seconds", type=float, default=45)
p.add_argument("--prompt", default=None, help="this command instead of the family's own")
p.add_argument("--scene", default="", choices=["", "wall", "closed", "far", "tray"], help="flat: isaac/edgeless.py")
p.add_argument("--hold", action="store_true", help="no policy: save the first camera images")
p.add_argument("--out", required=True)
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402
import omni.usd  # noqa: E402
from isaacsim.core.experimental.prims import RigidPrim  # noqa: E402
from pxr import Usd, UsdGeom, UsdLux  # noqa: E402

import edgeless  # noqa: E402
import flatlab_bench  # noqa: E402
import skill_c as C  # noqa: E402
import skill_cloth  # noqa: E402
import skill_pen  # noqa: E402
import skills_ab as S  # noqa: E402
from droid_robot import ASSETS, GRIPPER, POLICY_HZ, ROBOT_USD, Droid, Policy  # noqa: E402
from perception import texture_table  # noqa: E402
from robot_cell import quat_to_R  # noqa: E402
from run_pools import POOLS, class_name  # noqa: E402

BASE = (0.0, 0.72, 0.755)         # where our robot stands, but at table height: table top 45 mm above the base as in sim-evals
_ref = C.add_reference_to_stage
C.add_reference_to_stage = lambda usd, path: _ref(ROBOT_USD if path == "/World/Franka" else usd, path)
skill_pen.HIGH_BASE = flatlab_bench.HIGH_BASE = BASE


class DroidMixin:
    """Our scene classes with the DROID robot: reset (object, placement, physics) and scoring stay, the robot start is replaced."""
    droid = None

    def _start_droid(self, settle_s):
        self.world.reset()
        if self.droid is None:
            self.droid = Droid("/World/Franka", BASE, np.deg2rad(self.cfg.robot_yaw_deg))
            stage = omni.usd.get_context().get_stage()
            link = stage.GetPrimAtPath("/World/Franka" + GRIPPER + "/base_link")
            cache = UsdGeom.BBoxCache(0, ["default", "render"], useExtentsHint=False)
            r = [cache.ComputeRelativeBound(stage.GetPrimAtPath(f"/World/Franka{GRIPPER}/{s}_inner_finger"), link).ComputeAlignedRange() for s in ("left", "right")]
            lo, hi = np.min([x.GetMin() for x in r], 0), np.max([x.GetMax() for x in r], 0)
            k = int(np.argmax(np.maximum(-lo, hi)))
            self.tip = np.zeros(3)
            self.tip[k] = hi[k] if hi[k] > -lo[k] else lo[k]
            print("[vla] finger tips in the gripper frame", np.round(self.tip, 4), flush=True)
            self.world.reset()
        self.droid.start()
        if self.scene != "cloth":
            self.objp = RigidPrim("/World/Thin")
        self.air = self.steps = 0
        self.hold_needed = int(round(self.cfg.hold_time_s * self.cfg.control_hz))
        for _ in range(int(settle_s * self.cfg.control_hz)):
            self._physics(self.substeps)

    def _start_robot(self):
        self._start_droid(0.5)

    def _finish_reset(self):
        self._start_droid(1.5)

    def _finish_reset_cloth(self):
        self._start_droid(3.0)

    def tcp(self):
        """Point 9 mm above the finger tips, as the Panda's TCP (S.TIP_BELOW_TCP)"""
        p, q = (v.numpy()[0] for v in self.droid.base_link.get_world_poses())
        R = quat_to_R(q)
        return p + R @ (self.tip * (1 - S.TIP_BELOW_TCP / np.linalg.norm(self.tip))), R, p

    def gripper_width(self):
        return self.droid.opening()


kind = {"flat": S.SkillEnv, "plate": S.SkillEnv, "pen": skill_pen.PenEnv, "cloth": skill_cloth.ClothEnv, "flatlab": flatlab_bench.BenchEnv}[a.family]
pool = {"flat": POOLS.get(a.pool), "plate": S.PLATE_OBJECTS, "pen": skill_pen.PEN_OBJECTS, "cloth": skill_cloth.CLOTH_OBJECTS, "flatlab": flatlab_bench.BENCH_OBJECTS}[a.family]
cfg = C.Cfg(object_pool=tuple(pool), control_hz=POLICY_HZ, safety=False, finger_friction=0.0, robot_base=BASE, thickness_mm=a.thickness)
Env = edgeless.make(kind, a.scene, DroidMixin) if a.scene else type("DroidEnv", (DroidMixin, kind), {})
S.PUSH_EDGE_GAP = (0.003, 0.050)                  # as run_e2e.py
env = Env(cfg, {"flat": "flat", "plate": "plate_push"}[a.family]) if kind is S.SkillEnv else Env(cfg)
if a.family == "flatlab":
    env.scene = "cloth"
texture_table(env)
stage = omni.usd.get_context().get_stage()
dome = UsdLux.DomeLight.Define(stage, "/World/Room")          # light of sim-evals scene 1
dome.CreateIntensityAttr(1000.0)
dome.CreateTextureFileAttr(f"{ASSETS}/backgrounds/brown_photostudio_01_4k.hdr")
dome.CreateTextureFormatAttr("latlong")
UsdGeom.Xformable(dome).AddRotateZOp().Set(135.0 + cfg.robot_yaw_deg)
for q in stage.Traverse():
    if "roundPlane" in q.GetName():
        UsdGeom.Imageable(q).MakeInvisible()
        break


def prompt(obj):
    if a.prompt:
        return a.prompt
    if a.family == "pen":
        return "take the pen out of the mug"
    return f"pick up the {class_name(obj)}"


os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
path, done = a.out + ".jsonl", set()
if os.path.exists(path):
    done = {(r["asset"], r["seed"]) for r in map(json.loads, open(path))}
policy = None if a.hold else Policy()
for i in range(a.n):
    for j, obj in enumerate(pool):
        seed = a.seed0 + i * len(pool) + j
        if (obj, seed) in done or (a.objects and obj not in a.objects):
            continue
        t0 = time.time()
        env.reset(seed, obj)
        for _ in range(30):
            env.world.render()
        tag = f"{a.out}_{obj.split('/')[-1]}_{seed}"
        if a.hold:
            from PIL import Image
            side, wrist = env.droid.images()
            Image.fromarray(np.concatenate([side, wrist], 1)[::2, ::2]).save(tag + ".png")
            print("[vla] start", obj, seed, "height", env.object_height(), "tcp", np.round(env.tcp()[0], 3), "width", env.gripper_width(), {k: env.obj_info[k] for k in ("x", "yaw", "mass")}, flush=True)
            continue
        policy.reset()
        vid = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "448x224", "-r", str(POLICY_HZ), "-i", "-",
                                "-pix_fmt", "yuv420p", tag + ".mp4"], stdin=subprocess.PIPE)
        top, closed, say = -1.0, 0, prompt(obj)
        for k in range(int(a.seconds * POLICY_HZ)):
            act = policy(env.droid, say)
            vid.stdin.write(np.ascontiguousarray(policy.view).tobytes())
            env.droid.act(act)
            env._physics(env.substeps)
            env.world.render()
            env._score()
            closed += act[7] > 0.5
            top = max(top, env.object_height())
            if env.success():
                break
        vid.stdin.close()
        r = dict(env.obj_info, seed=seed, family=a.family, prompt=say, success=bool(env.success()), max_height=top, closed_steps=int(closed), steps=k + 1,
                 wall_s=time.time() - t0)
        if a.scene:
            r.update(scene=a.scene, lift_line=env.lift_line(), picked=top > env.lift_line())
        with open(path, "a") as f:
            f.write(json.dumps(r, default=float) + "\n")
        print(f"[vla] {obj} seed {seed} '{say}': {'OK' if r['success'] else 'FAIL'} max height {top:.3f} closed {closed} steps {k + 1} {r['wall_s']:.0f}s", flush=True)
app.close()

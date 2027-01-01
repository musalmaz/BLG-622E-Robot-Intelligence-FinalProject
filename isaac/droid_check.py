#!/usr/bin/env python
"""Setup check for a DROID policy: the three sim-evals scenes (Isaac Sim 6.2 instead of Isaac Lab / Isaac Sim 5.0), no placement changes, like the
original. sim-evals has no success test; here: the object rests inside the container with the gripper open (see inside()), videos for the eye.
  python isaac/droid_check.py --scene 1 --n 3 --out results/isaac/pi05/check
"""
import argparse
import json
import os
import subprocess
import time

p = argparse.ArgumentParser()
p.add_argument("--scene", type=int, required=True)
p.add_argument("--n", type=int, default=3)
p.add_argument("--seconds", type=float, default=30)
p.add_argument("--hold", action="store_true", help="no policy: hold the home pose for 2 s and save the camera images")
p.add_argument("--out", required=True)
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402
import omni.usd  # noqa: E402
from isaacsim.core.api import World  # noqa: E402
from isaacsim.core.experimental.prims import RigidPrim  # noqa: E402
from pxr import Usd, UsdGeom, UsdLux  # noqa: E402

from droid_robot import ASSETS, POLICY_HZ, Droid, Policy  # noqa: E402

PROMPT, OBJ, INTO = {1: ("put the cube in the bowl", "rubiks_cube", "_24_bowl"), 2: ("put the can in the mug", "_10_potted_meat_can", "_25_mug"),
                     3: ("put banana in the bin", "_11_banana", "small_KLT_visual_collision")}[a.scene]
SUB = 8
world = World(stage_units_in_meters=1.0, physics_dt=1 / (POLICY_HZ * SUB), rendering_dt=1 / POLICY_HZ)
stage = omni.usd.get_context().get_stage()
sc = stage.DefinePrim("/World/scene", "Xform")
sc.GetReferences().AddReference(f"{ASSETS}/scene{a.scene}.usd", "/World")
light = UsdLux.SphereLight.Define(stage, "/World/sphere")
light.CreateIntensityAttr(5000.0)
UsdGeom.Xformable(light).AddTranslateOp().Set((0.0, -0.6, 0.7))
Droid.add("/World/Droid")
robot = Droid("/World/Droid")
size = lambda path: UsdGeom.BBoxCache(0, ["default", "render"]).ComputeWorldBound(stage.GetPrimAtPath(path)).ComputeAlignedRange()
box, top = size(f"/World/scene/{INTO}"), size("/World/scene/table").GetMax()[2]
print("[droid] table top", round(top, 4), "container", [round(v, 3) for v in box.GetSize()], flush=True)
os.makedirs(a.out, exist_ok=True)
policy = None if a.hold else Policy()
for ep in range(a.n):
    world.reset()
    robot.start()
    obj, into = (RigidPrim(f"/World/scene/{n}") for n in (OBJ, INTO))
    pos = lambda q: q.get_world_poses()[0].numpy()[0]
    for _ in range(40 if ep == 0 else 10):
        world.render()
    if a.hold:
        from PIL import Image
        for _ in range(240):
            world.step(render=False)
        for _ in range(20):
            world.render()
        q = robot.joints()
        print("[droid] joints after 2 s", np.round(q, 3), "base link", np.round(robot.base_link.get_world_poses()[0].numpy()[0], 3), "opening", robot.opening(), "obj", pos(obj), flush=True)
        act = np.r_[q[robot.arm], 1.0]
        robot.act(act)
        for _ in range(180):
            world.step(render=False)
        print("[droid] closed", np.round(robot.joints(), 3), "opening", robot.opening(), flush=True)
        for n, im in zip(("side", "wrist"), robot.images()):
            Image.fromarray(im).save(f"{a.out}/scene{a.scene}_{n}.png")
        break
    policy.reset()
    vid = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", "448x224", "-r", str(POLICY_HZ), "-i", "-",
                            "-pix_fmt", "yuv420p", f"{a.out}/scene{a.scene}_{ep}.mp4"], stdin=subprocess.PIPE)
    t0, inside, lifted = time.time(), 0, 0.0
    z0 = pos(obj)[2]
    for k in range(int(a.seconds * POLICY_HZ)):
        act = policy(robot, PROMPT)
        vid.stdin.write(np.ascontiguousarray(policy.view).tobytes())
        robot.act(act)
        for _ in range(SUB):
            world.step(render=False)
        world.render()
        po, pi = pos(obj), pos(into)
        lifted = max(lifted, float(po[2] - z0))
        ok = np.hypot(*(po - pi)[:2]) < 0.4 * min(box.GetSize()[0], box.GetSize()[1]) and po[2] < top + box.GetSize()[2] + 0.04 and robot.opening() > 0.06
        inside = inside + 1 if ok else 0
        if inside >= POLICY_HZ:
            break
    vid.stdin.close()
    r = dict(scene=a.scene, episode=ep, prompt=PROMPT, success=inside >= POLICY_HZ, max_lift=lifted, steps=k + 1, wall_s=time.time() - t0)
    with open(f"{a.out}/check.jsonl", "a") as f:
        f.write(json.dumps(r) + "\n")
    print("[droid]", r, flush=True)
app.close()

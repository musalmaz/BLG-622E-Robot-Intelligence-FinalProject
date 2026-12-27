#!/usr/bin/env python3
"""The complete camera-only system without Isaac Sim: a kinematic arm (Panda kinematics, a stiff table, no object) and saved stereo images behind the
interfaces a real cell would fill (isaac/robot_cell.py Arm, LiveRig). Checks that nothing imports or asks the simulator; the object cannot be lifted.
  ~/musa_work/robometer/env/bin/python tools/cell_dry_run.py <folder of isaac/capture_scenes.py> [scene numbers]     (tools/vision_server.py running)"""
import json
import os
import sys

import numpy as np

for m in ("isaacsim", "omni", "pxr", "carb"):
    sys.modules[m] = None                                    # any import of the simulator raises ImportError
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../isaac"))
import e2e  # noqa: E402
import vision_client  # noqa: E402
from perception import StereoSetup  # noqa: E402
from robot_cell import FINGER_OPEN, Arm, LiveRig, RobotCell  # noqa: E402
from skill_c import Cfg  # noqa: E402
from skill_pen import HIGH_BASE, TOP_CAM  # noqa: E402


class KinematicArm(Arm):
    def __init__(self, cfg):
        self.q = np.r_[np.array(cfg.home_q, float), FINGER_OPEN, FINGER_OPEN]
        self.base, self.table_z = (cfg.robot_base, np.deg2rad(cfg.robot_yaw_deg)), cfg.table_z
        self.target, self.f = self.q.copy(), np.zeros(3)

    def joints(self):
        return self.q.copy()

    def command(self, q):
        self.target = np.array(q, float)

    def grip_effort(self, newton):
        pass

    def wait(self):
        old = self.q.copy()
        self.q = self.q + 0.8 * (self.target - self.q)
        p, R = self.hand_pose()
        tip = p + R[:, 2] * 0.1123
        deep = self.table_z - tip[2] if tip[1] < 0.3 else 0.0         # finger tips in the table: they stay, the force shows it
        self.f = np.array([0, 0, 2e3 * max(deep, 0.0)])
        if deep > 0.005:
            self.q[:7] = old[:7]

    def external_force(self):
        return self.f + np.random.default_rng().normal(0, 0.3, 3)


root = sys.argv[1]
rows = [json.loads(x) for x in open(f"{root}/rows.jsonl")]
for i in map(int, sys.argv[2:] or [0]):
    pen, z = rows[i]["family"] == "pen", np.load(f"{root}/{i}.npz")
    cfg = Cfg(robot_base=HIGH_BASE) if pen else Cfg()
    env = RobotCell(cfg, KinematicArm(cfg))
    rig = LiveRig(env, StereoSetup(footprint="topray", **(TOP_CAM if pen else {})), lambda: (z["left"], z["right"]))
    vision_client.attach(rig)
    e2e.VISION = True
    r = e2e.run_e2e_episode(env, rig, 1, None, order="learned")
    print(f"[dry] {rows[i]['asset']:28s} class {r['pred_class']:10s} -> {r['selected']}: {r['result']}, {r['steps']} control steps, "
          f"tries {[x.get('result') or x.get('reason') for x in r.get('log') or []]}", flush=True)

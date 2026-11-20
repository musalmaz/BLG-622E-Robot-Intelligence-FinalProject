#!/usr/bin/env python
"""Phase 9.5 feasibility: can the Panda tip a thin flat object up against a drawer wall in MuJoCo (pivoting against a wall)?

Primitive tried: the closed gripper's fingertip touches the object's near edge at table level (side of the robot), pushes it toward
the back wall until it touches, then keeps moving toward the wall AND up at an angle phi: friction on the near edge lifts it while the
far bottom edge pivots in the wall-table corner. Then the finger is withdrawn and the object is left to settle.
Measured: the object's tilt (angle of its plate normal from vertical) during and after, whether it stays leaning / standing, contacts.
Simulator pose (no perception). Drawer widened in x (drawer_gap_x) so the hand body fits; object edges aligned with the walls (yaw 0).
PYTHONPATH=. python tools/faz9_wall_lean_feasibility.py -> results/faz9/wall_lean_feasibility.jsonl + summary"""
import argparse
import itertools
import json
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import numpy as np

from thinobj.config import load_config
from thinobj.control import primitives as P
from thinobj.control.arm import R_DOWN, ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.safety import SafetyLayer
from thinobj.env.scenarios import scene_override
from thinobj.experiments.runner import make_env

p = argparse.ArgumentParser()
p.add_argument("--phi", type=float, nargs="+", default=[20, 35, 50], help="push angle above horizontal after the wall contact (deg)")
p.add_argument("--h0", type=float, nargs="+", default=[0.5, 1.5], help="fingertip lowest point above the table (mm)")
p.add_argument("--thick", type=float, nargs="+", default=[2, 5])
p.add_argument("--seeds", type=int, default=3)
p.add_argument("--travel", type=float, default=0.08, help="finger travel along the angled push (m)")
p.add_argument("--mount", default="low", choices=["low", "high"])
p.add_argument("--out", default="results/faz9/wall_lean_feasibility.jsonl")
a = p.parse_args()

TIP_BELOW_EEF = 0.009            # the lowest finger point is ~9 mm below the eef site with the hand down (9.3 calibration: touch_z)


def tilt_deg(env):
    R = env.sim.data.body_xmat[env.cube_body_id].reshape(3, 3)
    return float(np.degrees(np.arccos(np.clip(abs(R[2, 2]), 0, 1))))


rows = []
for th, phi, h0 in itertools.product(a.thick, a.phi, a.h0):
    ov = scene_override("card_drawer") + [f"env.thin.thickness_mm={th}", "env.thin.yaw_range_deg=[0,0]", "env.thin.drawer_gap_x=[0.07,0.08]",
                                          "env.thin.drawer_gap=[0.015,0.03]", "ablation.perception=oracle"]
    if a.mount == "high":
        ov.append("env.thin.robot_base_z=0.52")
    cfg = load_config("configs/final.yaml", ov)
    env = make_env(cfg)
    for k in range(a.seeds):
        seed = 970000 + k
        env.reseed(seed)
        obs = env.reset()
        ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
        safety = SafetyLayer(cfg)
        pos = env.sim.data.body_xpos[env.cube_body_id].copy()
        hy = float(env.thin_obj.size[1])                     # half extent along y (yaw 0)
        inner = env.drawer_inner
        gap_back = pos[1] - hy - inner["y"][0]
        zt = env.table_z
        z0 = zt + TIP_BELOW_EEF + h0 * 1e-3
        start = np.array([pos[0], pos[1] + hy + 0.012, z0])  # fingertip just off the near (+y) edge
        log = dict(seed=seed, thickness_mm=th, phi=phi, h0_mm=h0, gap_back=gap_back, L=2 * hy, wall_h=inner["height"])
        tilts, unsafe = [], None

        def run(gen):
            global obs
            nonlocal_unsafe = None
            for act in gen:
                st = safety.check(env)
                if st.violated:
                    return f"{st.reason}:{st.detail or ''}"[:60]
                o, *_ = env.step(act)
                ctx.obs = o
                tilts.append(tilt_deg(env))
            return None

        steps = [
            P.move(ctx, np.array([start[0], start[1], zt + 0.10]), R_DOWN, 1.0, tol=0.01, max_steps=200),
            P.move(ctx, start, R_DOWN, 1.0, speed=0.3, tol=0.003, max_steps=200),
            P.move(ctx, start + np.array([0, -(0.012 + gap_back + 0.002), 0]), R_DOWN, 1.0, speed=0.15, tol=0.003, max_steps=200),
        ]
        for g in steps:
            unsafe = run(g)
            if unsafe:
                break
        log["reached_wall_tilt"] = tilts[-1] if tilts else 0.0
        if not unsafe:
            cur = ctx.obs["robot0_eef_pos"].copy()
            d = np.array([0.0, -np.cos(np.radians(phi)), np.sin(np.radians(phi))])
            unsafe = run(P.move(ctx, cur + d * a.travel, R_DOWN, 1.0, speed=0.12, tol=0.004, max_steps=300))
        log["max_tilt"] = max(tilts) if tilts else 0.0
        log["tilt_before_release"] = tilts[-1] if tilts else 0.0
        # withdraw: up and back toward the robot, then let it settle 1.5 s
        cur = ctx.obs["robot0_eef_pos"].copy()
        run(P.move(ctx, cur + np.array([0, 0.03, 0.06]), R_DOWN, 1.0, speed=0.3, tol=0.01, max_steps=80))
        for _ in range(30):
            o, *_ = env.step(np.zeros(env.action_dim))
            ctx.obs = o
        log["final_tilt"] = tilt_deg(env)
        log["final_top_z_mm"] = float((env.sim.data.body_xpos[env.cube_body_id][2] - zt) * 1e3)
        log["unsafe"] = unsafe
        rows.append(log)
        print(json.dumps({k: (round(v, 1) if isinstance(v, float) else v) for k, v in log.items()}), flush=True)
    env.close()
os.makedirs(os.path.dirname(a.out), exist_ok=True)
with open(a.out, "w") as f:
    f.writelines(json.dumps(r) + "\n" for r in rows)
print("\nsummary (final tilt >= 30 deg = leaning / standing after release):")
for (th, phi, h0), grp in itertools.groupby(rows, key=lambda r: (r["thickness_mm"], r["phi"], r["h0_mm"])):
    g = list(grp)
    lean = sum(r["final_tilt"] >= 30 for r in g)
    print(f"  t={th:g} mm phi={phi:g} h0={h0:g} mm: max tilt {np.mean([r['max_tilt'] for r in g]):5.1f}, final tilt "
          f"{[round(r['final_tilt']) for r in g]}, leaning {lean}/{len(g)}, unsafe {[r['unsafe'] for r in g if r['unsafe']]}")

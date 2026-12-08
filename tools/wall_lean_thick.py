#!/usr/bin/env python
"""Wall lean (D) with a thick object, as in the literature (Zhou & Held 2022: boxes 5 cm thick; Yang et al. 2024: 3-4 cm).
Phase 9.5 tried 2-5 mm objects: the fingertip slid over the side face and nothing tipped (184 trials, 0 lifts). Here the object is
t = 10-20 mm thick, so its side face is tall enough for the fingertip to push against.

Primitive (same as tools/faz9_wall_lean_feasibility.py, trial 1): the closed fingertip touches the near (robot-side) face at height
h0, pushes the object to the back wall, then keeps pushing toward the wall AND up at angle phi: the far bottom edge pivots in the
wall-table corner and the near edge rises. Optional grasp (--grasp): if the object ends leaning, the open hand comes down from above on
its raised near edge (closing axis along y, across the thickness), closes and lifts 10 cm.
Simulator pose (no perception), object edges aligned with the walls (yaw 0).
  PYTHONPATH=. python tools/wall_lean_thick.py --thick 20 --grasp -> results/wall_lean/thick.jsonl + summary"""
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
p.add_argument("--scene", default="wide_drawer", help="skill scene with a back wall (wide_drawer, card_drawer)")
p.add_argument("--thick", type=float, nargs="+", default=[20])
p.add_argument("--phi", type=float, nargs="+", default=[20, 35, 50, 65], help="push angle above horizontal after the wall contact (deg)")
p.add_argument("--h0", type=float, nargs="+", default=[3, 8], help="fingertip lowest point above the table (mm)")
p.add_argument("--seeds", type=int, default=2)
p.add_argument("--travel", type=float, default=0.10, help="finger travel along the angled push (m)")
p.add_argument("--grasp", action="store_true", help="after a lean, grasp the raised edge from above and lift")
p.add_argument("--set", nargs="*", default=[], help="extra config overrides")
p.add_argument("--out", default="results/wall_lean/thick.jsonl")
a = p.parse_args()

TIP_BELOW_EEF = 0.009            # lowest finger point below the eef site with the hand down (Phase 9.3 calibration)


def tilt_deg(env):
    R = env.sim.data.body_xmat[env.cube_body_id].reshape(3, 3)
    return float(np.degrees(np.arccos(np.clip(abs(R[2, 2]), 0, 1))))


def top_edge(env, hx, hy, hz):
    """World position of the highest point of the object's box (the raised edge's midpoint, approximately)."""
    R = env.sim.data.body_xmat[env.cube_body_id].reshape(3, 3)
    c = env.sim.data.body_xpos[env.cube_body_id]
    corners = np.array([c + R @ np.array([sx * hx, sy * hy, sz * hz]) for sx in (-1, 1) for sy in (-1, 1) for sz in (-1, 1)])
    top = corners[np.argsort(corners[:, 2])[-4:]]                  # the four highest corners = the raised edge (both faces)
    return top.mean(0), top


rows = []
for th, phi, h0 in itertools.product(a.thick, a.phi, a.h0):
    ov = scene_override(a.scene) + [f"env.thin.thickness_mm={th}", "env.thin.yaw_range_deg=[0,0]", "ablation.perception=oracle", *a.set]
    cfg = load_config("configs/final.yaml", ov)
    env = make_env(cfg)
    for k in range(a.seeds):
        seed = 975000 + k
        env.reseed(seed)
        obs = env.reset()
        ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
        safety = SafetyLayer(cfg)
        pos = env.sim.data.body_xpos[env.cube_body_id].copy()
        hx, hy, hz = (float(v) for v in env.thin_obj.size)
        # the scene may place the box rotated by 90 deg at yaw 0: take the half extent along y from the body frame
        R0 = env.sim.data.body_xmat[env.cube_body_id].reshape(3, 3)
        half_y = float(abs(R0[1, 0]) * hx + abs(R0[1, 1]) * hy)
        inner = env.drawer_inner
        gap_back = pos[1] - half_y - inner["y"][0]
        zt = env.table_z
        z0 = zt + TIP_BELOW_EEF + h0 * 1e-3
        start = np.array([pos[0], pos[1] + half_y + 0.015, z0])
        log = dict(seed=seed, thickness_mm=th, phi=phi, h0_mm=h0, gap_back=gap_back, L=2 * half_y, wall_h=inner["height"])
        tilts = []

        def run(gen):
            for act in gen:
                st = safety.check(env)
                if st.violated:
                    return f"{st.reason}:{st.detail or ''}"[:60]
                o, *_ = env.step(act)
                ctx.obs = o
                tilts.append(tilt_deg(env))
            return None

        unsafe = None
        for g in (P.move(ctx, np.array([start[0], start[1], zt + 0.10]), R_DOWN, 1.0, tol=0.01, max_steps=200),
                  P.move(ctx, start, R_DOWN, 1.0, speed=0.3, tol=0.003, max_steps=200),
                  P.move(ctx, start + np.array([0, -(0.015 + gap_back + 0.002), 0]), R_DOWN, 1.0, speed=0.15, tol=0.003, max_steps=200)):
            unsafe = run(g)
            if unsafe:
                break
        if not unsafe:
            cur = ctx.obs["robot0_eef_pos"].copy()
            d = np.array([0.0, -np.cos(np.radians(phi)), np.sin(np.radians(phi))])
            unsafe = run(P.move(ctx, cur + d * a.travel, R_DOWN, 1.0, speed=0.12, tol=0.004, max_steps=300))
        p1 = env.sim.data.body_xpos[env.cube_body_id]
        log["obj_dy_mm"] = float((p1[1] - pos[1]) * 1e3)                  # displacement during the pushes (- = toward the wall)
        log["obj_dz_mm"] = float((p1[2] - pos[2]) * 1e3)
        log["tip_z_mm"] = float((ctx.obs["robot0_eef_pos"][2] - TIP_BELOW_EEF - zt) * 1e3)
        log["max_tilt"] = max(tilts) if tilts else 0.0
        log["tilt_before_release"] = tilts[-1] if tilts else 0.0
        cur = ctx.obs["robot0_eef_pos"].copy()
        run(P.move(ctx, cur + np.array([0, 0.04, 0.04]), R_DOWN, 1.0, speed=0.3, tol=0.01, max_steps=80))
        for _ in range(30):
            o, *_ = env.step(np.zeros(env.action_dim))
            ctx.obs = o
        log["final_tilt"] = tilt_deg(env)
        log["unsafe"] = unsafe
        log["lifted"] = None
        if a.grasp and log["final_tilt"] >= 20 and not unsafe:
            mid, _ = top_edge(env, hx, hy, hz)
            log["edge_z_mm"] = float((mid[2] - zt) * 1e3)
            above = mid + np.array([0, 0, 0.08])
            down = mid + np.array([0, 0, TIP_BELOW_EEF + 0.004 - 0.015])     # fingertips ~15 mm below the edge
            gunsafe = None
            for g in (P.move(ctx, above, R_DOWN, -1.0, speed=0.4, tol=0.01, max_steps=200),
                      P.move(ctx, down, R_DOWN, -1.0, speed=0.15, tol=0.004, max_steps=200)):
                gunsafe = run(g)
                if gunsafe:
                    break
            if not gunsafe:
                cur = ctx.obs["robot0_eef_pos"].copy()
                run(P.hold(ctx, 25, 1.0))                                    # close
                gunsafe = run(P.move(ctx, cur + np.array([0, 0.02, 0.10]), R_DOWN, 1.0, speed=0.2, tol=0.01, max_steps=200))
                run(P.hold(ctx, 20, 1.0))
            log["grasp_unsafe"] = gunsafe
            log["lifted"] = bool(env._check_success())
            log["obj_z_mm"] = float((env.sim.data.body_xpos[env.cube_body_id][2] - zt) * 1e3)
        rows.append(log)
        print(json.dumps({k: (round(v, 1) if isinstance(v, float) else v) for k, v in log.items()}), flush=True)
    env.close()
os.makedirs(os.path.dirname(a.out), exist_ok=True)
with open(a.out, "w") as f:
    f.writelines(json.dumps(r) + "\n" for r in rows)
print("\nsummary (final tilt >= 20 deg = leaning after release):")
for key, grp in itertools.groupby(rows, key=lambda r: (r["thickness_mm"], r["phi"], r["h0_mm"])):
    g = list(grp)
    print(f"  t={key[0]:g} mm phi={key[1]:g} h0={key[2]:g} mm: max tilt {[round(r['max_tilt']) for r in g]}, final "
          f"{[round(r['final_tilt']) for r in g]}, lifted {[r['lifted'] for r in g]}, unsafe {[r['unsafe'] for r in g if r['unsafe']]}")

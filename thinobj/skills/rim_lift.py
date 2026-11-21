"""Skill A2: rim lift. Pick up a plate from below its rim (data/service_plate.jpg): one finger slides UNDER the lip (the lip hangs above
the table), the other above it, the fingers close across the lip and the plate is lifted.

The hand is horizontal with the fingers closing vertically (as in the edge slide's pinch), then pitched by the rim slope so the fingers
slide along the rim surface: a horizontal lower finger would run into the rim underside, which slopes down toward the foot.
The Panda hand body reaches 26 mm behind the grip point and +-10 cm across the closing axis, so it only clears the table when the lip is
near the free edge (the hand hangs past the edge): an applicability condition. A plate farther in would first need the preparation skill
(E: push it to the edge), not implemented."""
from __future__ import annotations

import numpy as np
from robosuite.utils import transform_utils as T

from .base import Applicability, GripperSpec, SceneFeatures, Skill, grasp_offset
from ..control import primitives as P
from ..control.arm import R_DOWN, R_MID, R_PINCH

LIP_T_ASSUMED = 0.004      # the lip underside is not visible from above: gap = measured lip top - this (the real lip is 3 mm)
GAP_MIN = 0.018            # lowest lip underside (m) the skill was tuned / validated on (lip tops 22-28 mm)
LIP_EDGE_MAX = 0.015       # near lip to the free edge (m): the hand body 26 mm behind the grip point must hang past the edge
# Tuned on 6 plates (seeds 940000-940005, simulator pose), 12 settings; docs/faz9_notlar.md. The finger collision meshes reach past the
# pads near the tips: ~8 mm opening -> the upper finger lands on the rim (miss), ~24 mm -> the lower finger hits the table.
OPEN_STEPS = 8             # close increments from fully open: ~16 mm opening (the Panda gripper moves 1/10 of its range per step)
INSERT = 0.012             # how far the grip point goes past the lip, along the rim (m)
Z_OFFSET = 0.004           # grip point height above the lip centre (m): +0 3/6, +2 5/6, +4 6/6


def _lip_frame(ctx):
    """Lip point nearest the robot base, the outward unit vector u (xy), the rim slope and the lip centreline height."""
    f = ctx.feat
    c = np.array(f.pos[:2])
    base = np.asarray(ctx.cfg.env.thin.robot_base_xy, float)
    u = base - c
    u /= np.linalg.norm(u)
    R = f.extra["plate_radius"]
    alpha = f.extra.get("rim_slope", np.deg2rad(20.0))
    z_mid = ctx.env.table_z + f.h_e - LIP_T_ASSUMED / 2 + Z_OFFSET
    off = grasp_offset(ctx)                          # 9.6 perturbation (first attempt only; zero by default)
    return c + R * u + off[:2], u, alpha, z_mid + off[2]


def _rim_R(ctx, lip_xy, u, alpha):
    """Horizontal pinch orientation (fingers close vertically), yawed toward the lip, pitched down by the rim slope."""
    Rh = ctx.arm.yawed(R_PINCH, lip_xy)
    lateral = np.cross([u[0], u[1], 0.0], [0, 0, 1.0])        # horizontal, perpendicular to the approach
    for sgn in (1, -1):                                       # pick the pitch whose approach axis points down (eef z)
        Rt = T.quat2mat(T.axisangle2quat(sgn * alpha * lateral)) @ Rh
        if Rt[2, 2] < 0:
            return Rt
    return Rh


def approach_rim(ctx):
    c = ctx.cfg.control
    lip_xy, u, alpha, z_mid = _lip_frame(ctx)
    ctx.R_grasp = _rim_R(ctx, lip_xy, u, alpha)
    d_out = np.array([u[0] * np.cos(alpha), u[1] * np.cos(alpha), np.sin(alpha)])     # outward-up along the rim
    ctx.rim_pre = np.array([*lip_xy, z_mid]) + 0.05 * d_out
    ctx.rim_in = np.array([*lip_xy, z_mid]) - INSERT * d_out
    top = ctx.env.table_z + c.rot_dz
    transit = ctx.env.table_z + c.transit_dz
    out = np.array([*(lip_xy + 0.10 * u), transit])
    rot = np.array([*(lip_xy + 0.10 * u), top])
    Rmid = ctx.arm.yawed(R_MID, rot[:2])
    cur = ctx.obs["robot0_eef_pos"]
    ok = yield from P.move(ctx, np.array([cur[0], cur[1], max(cur[2], transit)]), P._cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from P.move(ctx, out, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from P.move(ctx, rot, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from P.move(ctx, rot, Rmid, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from P.move(ctx, rot, ctx.R_grasp, -1.0, tol=0.01, max_steps=300))
    # partial opening: from fully open, OPEN_STEPS close increments, then hold (action 0 keeps the target)
    if ok:
        yield from P.hold(ctx, 12, -1.0)
        for _ in range(OPEN_STEPS):
            a, *_ = ctx.arm.action(ctx.obs, rot, ctx.R_grasp, 1.0)
            yield a
        yield from P.hold(ctx, 10, 0.0)
        ctx.info["open_width"] = float(ctx.obs["gripper_width"])
    ok = ok and (yield from P.move(ctx, ctx.rim_pre, ctx.R_grasp, 0.0, tol=0.004, max_steps=300))
    if not ok:
        ctx.info["fail_reason"] = "approach_unreachable"
    return ok


def insert_rim(ctx):
    ok = yield from P.move(ctx, ctx.rim_in, ctx.R_grasp, 0.0, speed=0.3, tol=0.004, max_steps=150)
    ctx.info["insert_ok"] = bool(ok)
    return True                         # a short stop (the lip touched) is fine: the close check decides


def close_rim(ctx):
    pos = ctx.obs["robot0_eef_pos"].copy()
    for _ in range(ctx.cfg.control.close_steps):
        a, *_ = ctx.arm.action(ctx.obs, pos, ctx.R_grasp, 1.0)
        yield a
    w = float(ctx.obs["gripper_width"])
    ctx.info["grip_width"] = w
    ok = w > 0.0015                     # closed on the lip (3 mm), not on nothing
    if not ok:
        ctx.info["fail_reason"] = "miss"
    return ok


def lift_rim(ctx):
    """Up and slightly back out over the edge (the far side of the plate swings down as it tilts)."""
    lip_xy, u, _, _ = _lip_frame(ctx)
    cur = ctx.obs["robot0_eef_pos"].copy()
    ok = yield from P.move(ctx, cur + np.array([0.0, 0.0, 0.03]), ctx.R_grasp, 1.0, speed=0.2, tol=0.008, max_steps=80)
    tgt = cur + np.array([0.04 * u[0], 0.04 * u[1], ctx.cfg.control.lift_height + ctx.feat.L / 2])
    ok = (yield from P.move(ctx, tgt, ctx.R_grasp, 1.0, speed=0.3, tol=0.01, max_steps=250)) or ok
    ok = ok or ctx.env.object_height() > ctx.env.thin.lift_height
    if not ok:
        ctx.info["fail_reason"] = "lift"
    return ok


def hold_rim(ctx):
    pos = ctx.obs["robot0_eef_pos"].copy()
    for _ in range(ctx.cfg.control.hold_steps):
        if ctx.env._check_success():
            return True
        a, *_ = ctx.arm.action(ctx.obs, pos, ctx.R_grasp, 1.0)
        yield a
    ok = bool(ctx.env._check_success())
    if not ok:
        ctx.info["fail_reason"] = "dropped"
    return ok


class RimLift(Skill):
    name = "rim_lift"
    description = ("pick a plate up from below its rim: one finger slides under the lip, which hangs above the table, the other above "
                   "it; needs a lip high enough above the table for the lower finger and near the free table edge")
    recovery = None

    def __init__(self, g: GripperSpec | None = None):
        self.g = g or GripperSpec()

    def executable(self, f: SceneFeatures) -> bool:
        return "plate_radius" in f.extra

    def applicable(self, f: SceneFeatures, g: GripperSpec | None, cfg) -> Applicability:
        if f.shape != "plate":
            return Applicability(False, ["no_lip"], {})
        lip_y = f.pos[1] + f.extra["plate_radius"]
        m = {"lip_gap": (f.h_e - LIP_T_ASSUMED) - GAP_MIN, "lip_to_edge": LIP_EDGE_MAX - (f.edge_y - lip_y)}
        reasons = [k for k, v in m.items() if v < 0]
        if f.edge_blocked:
            reasons.append("edge_blocked")
        return Applicability(not reasons, reasons, {k: float(v) for k, v in m.items()})

    def phases(self) -> list:
        return [("approach", approach_rim), ("insert", insert_rim), ("close", close_rim), ("lift", lift_rim), ("hold", hold_rim)]

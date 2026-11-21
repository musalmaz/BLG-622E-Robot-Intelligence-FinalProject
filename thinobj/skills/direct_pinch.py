"""Skill A: direct pinch (formulation §2.A). Examples: a pen / straw lying on the table, a raised-rim plate (pinched across the rim wall).

Phases: approach (above the grasp point, hand down, closing axis perpendicular to the pen axis / to the rim wall) -> descend (slowly until
a finger touches the table or the object: contact force threshold, then back off) -> close (check the opening) -> lift -> hold.
The scene features come from `ctx.feat` (SceneFeatures); for pen / plate they are the simulator's (oracle) until 9.2 adds perception."""
from __future__ import annotations

import numpy as np
from robosuite.utils import transform_utils as T

from .base import Applicability, GripperSpec, SceneFeatures, Skill, grasp_offset
from ..control import primitives as P
from ..control.arm import R_DOWN
from ..control.safety import contact_summary

TOUCH_N = 3.0               # contact force (N) that ends the descent
BACKOFF = 0.001             # rise after the touch (m)
DESCEND_STEP = 0.0015       # descent per step (m), 3 cm/s
MIN_EEF_Z = -0.004          # never command the eef below table + this (the pads reach ~4.5 mm below the eef site)


def _wrap_half_pi(a):
    """The parallel gripper is symmetric under a 180 deg turn: keep the hand yaw in [-pi/2, pi/2] (wrist limits)."""
    return float((a + np.pi / 2) % np.pi - np.pi / 2)


def grasp_pose(f: SceneFeatures):
    """(x, y) of the grasp point and the hand yaw phi (R = Rz(phi) R_DOWN closes along Rz(phi) [-1, 0, 0])."""
    if f.shape == "plate":
        # rim point nearest the robot (the base is at +y, beyond the free edge; the far -y side lies in the elbow-limit region, y < ~0.13,
        # where the hand cannot reach down: 16/20 `no_touch` in the first calibration), closing radially (across the rim wall)
        c = np.array(f.pos[:2])
        r = f.extra["rim_radius"]
        return c + np.array([0.0, r]), _wrap_half_pi(np.pi / 2)
    if f.shape == "pen":
        # pen axis = body y rotated by yaw; close along body x (perpendicular to the axis), at the centre
        return np.array(f.pos[:2]), _wrap_half_pi(f.yaw)
    # flat box / disk: close across the shortest side
    if f.shape == "box":
        return np.array(f.pos[:2]), _wrap_half_pi(f.yaw if f.extra.get("short_axis", "x") == "x" else f.yaw + np.pi / 2)
    return np.array(f.pos[:2]), 0.0


def grasp_width(f: SceneFeatures) -> float:
    if f.shape == "plate":
        return float(f.extra["rim_t"])
    if f.shape == "pen":
        return float(f.t)
    return float(f.W)


def approach(ctx):
    f = ctx.feat
    xy, phi = grasp_pose(f)
    xy = xy + grasp_offset(ctx)[:2]                  # 9.6 perturbation (first attempt only; zero by default)
    ctx.R_grasp = T.euler2mat([0, 0, phi]) @ R_DOWN
    ctx.grasp_xy = xy
    c = ctx.cfg.control
    top = ctx.env.table_z + max(c.transit_dz, f.h_e + 0.03)
    cur = ctx.obs["robot0_eef_pos"]
    ok = yield from P.move(ctx, np.array([cur[0], cur[1], top]), P._cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from P.move(ctx, np.array([*xy, top]), ctx.R_grasp, -1.0, tol=0.005, max_steps=300))
    if not ok:
        ctx.info["fail_reason"] = "approach_unreachable"
    return ok


def descend(ctx):
    """Lower the open hand until a finger touches the table or the object (normal force > TOUCH_N), then back off."""
    zt = ctx.env.table_z
    z = ctx.obs["robot0_eef_pos"][2]
    for _ in range(200):
        s = contact_summary(ctx.env)
        if s["robot_table"] > TOUCH_N or s["robot_object"] > TOUCH_N:
            ctx.info["touch_z"] = float(ctx.obs["robot0_eef_pos"][2] - zt)
            ctx.info["touch_on"] = "table" if s["robot_table"] > TOUCH_N else "object"
            target = np.array([*ctx.grasp_xy, ctx.obs["robot0_eef_pos"][2] + BACKOFF])
            yield from P.move(ctx, target, ctx.R_grasp, -1.0, speed=0.3, tol=0.002, max_steps=30)
            return True
        z = max(z - DESCEND_STEP, zt + MIN_EEF_Z)
        a, *_ = ctx.arm.action(ctx.obs, np.array([*ctx.grasp_xy, z]), ctx.R_grasp, -1.0, speed=0.3)
        yield a
    ctx.info["fail_reason"] = "no_touch"
    return False


def close(ctx):
    c = ctx.cfg.control
    pos = ctx.obs["robot0_eef_pos"].copy()
    for _ in range(c.close_steps):
        a, *_ = ctx.arm.action(ctx.obs, pos, ctx.R_grasp, 1.0)
        yield a
    w = float(ctx.obs["gripper_width"])
    ctx.info["grip_width"] = w
    ok = w > 0.5 * grasp_width(ctx.feat)                    # ~0 = closed on nothing
    if not ok:
        ctx.info["fail_reason"] = "miss"
    return ok


def lift(ctx):
    """Straight up; the rise covers the object's own hanging length (a plate held at its rim tilts and hangs below the fingers)."""
    c = ctx.cfg.control
    cur = ctx.obs["robot0_eef_pos"].copy()
    rise = c.lift_height + (0.5 * ctx.feat.L if ctx.feat.shape == "plate" else 0.0)
    ok = yield from P.move(ctx, cur + np.array([0, 0, rise]), ctx.R_grasp, 1.0, speed=0.4, tol=0.01, max_steps=200)
    # the arm may stop short of the target (reach); what matters is the object's height above its support
    ok = ok or ctx.env.object_height() > ctx.env.thin.lift_height
    if not ok:
        ctx.info["fail_reason"] = "lift"
    return ok


def hold(ctx):
    c = ctx.cfg.control
    pos = ctx.obs["robot0_eef_pos"].copy()
    for _ in range(c.hold_steps):
        if ctx.env._check_success():
            return True
        a, *_ = ctx.arm.action(ctx.obs, pos, ctx.R_grasp, 1.0)
        yield a
    ok = bool(ctx.env._check_success())
    if not ok:
        ctx.info["fail_reason"] = "dropped"
    return ok


class DirectPinch(Skill):
    name = "direct_pinch"
    description = ("grasp the object directly from above with the parallel gripper (pen, straw, raised plate rim); needs an edge high "
                   "enough for the fingertips and a grasp width inside the gripper opening")
    recovery = None          # 9.6 adds the closed loop

    def __init__(self, g: GripperSpec | None = None, delta: float = 0.005):
        self.g = g or GripperSpec()
        self.delta = delta

    def applicable(self, f: SceneFeatures, g: GripperSpec | None, cfg) -> Applicability:
        """Formulation §2.A: h_e >= h_min (per cross-section: flat 7 mm, round 2 mm; GripperSpec), grasp width <= w_max - delta, side clearance >= b_f + delta (unknown until 9.2 = assumed),
        the object is free (not inside a holder: pose lying)."""
        g = g or self.g
        if f.shape == "plate":                    # plates are picked up from below the rim (rim_lift), not pinched from above
            return Applicability(False, ["plate"], {})
        m = {"h_e": f.h_e - g.h_min(f.cross_section, f.L), "width": (g.w_max - self.delta) - grasp_width(f)}
        if f.clearance is not None:
            m["clearance"] = f.clearance - (g.b_f + self.delta)
        reasons = [k for k, v in m.items() if v < 0]
        if f.pose != "lying":
            reasons.append("pose_" + f.pose)
        return Applicability(not reasons, reasons, {k: float(v) for k, v in m.items()})

    def phases(self) -> list:
        return [("approach", approach), ("descend", descend), ("close", close), ("lift", lift), ("hold", hold)]

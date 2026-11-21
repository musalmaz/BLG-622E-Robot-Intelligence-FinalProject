"""Skill B: axial extraction (formulation §2.B). A pen leaning in a holder: grasp the exposed part and pull it out along its own axis.

The hand comes in along the pen axis from above (approach = -axis) with the fingers closing across the lean plane (horizontal, so they
open sideways and not into the rim the pen rests on). The grip point goes down the axis only so far that the fingertips (12.5 mm beyond
the grip point) stay above the holder rim. Then: close, pull along the axis by the holder depth + a margin, rise, hold.
Scene features (SceneFeatures.extra): axis (unit, bottom -> top), top (tip point), holder (center, radius, height)."""
from __future__ import annotations

import numpy as np

from .base import Applicability, GripperSpec, SceneFeatures, Skill, grasp_offset
from ..control import primitives as P

TIP_REACH = 0.0125          # fingertips beyond the grip point along the approach (m), measured (docs/faz9_notlar.md, rim lift)
RIM_CLEAR = 0.005           # fingertips stay this far above the rim, along the axis (m)
# grasp low (just above the rim, at most DEPTH_MAX below the tip): less of the pen hangs below the fingers while it is pulled out
DEPTH_MAX = 0.10
DEPTH_MIN = 0.004           # below this the pads hold too little of the pen (pad from 4.4 mm ahead to 11.6 mm behind the grip point)
EXPOSED_MIN = TIP_REACH + RIM_CLEAR + DEPTH_MIN     # exposed length along the axis the skill needs (~22 mm)
MISS_W = 0.003              # opening below this after closing = closed on nothing (m)
PULL_MARGIN = 0.05          # pull along the axis by the holder depth / cos(tilt) + this (m)


def _frame(f: SceneFeatures, R_ref=None):
    """(axis, hand orientation). The parallel gripper is symmetric under a half turn about the approach axis: of the two closing
    directions (+c, -c) take the one closer to R_ref (the current hand orientation), the other often runs into the wrist limits."""
    a = np.asarray(f.extra["axis"], float)
    a = a / np.linalg.norm(a)
    if a[2] < 0:
        a = -a
    c = np.cross(a, [0.0, 0.0, 1.0])                 # closing axis: horizontal, across the lean plane
    if np.linalg.norm(c) < 1e-6:                     # vertical pen: any horizontal axis
        c = np.array([1.0, 0.0, 0.0])
    c = c / np.linalg.norm(c)
    z = -a                                            # approach (eef z) down the axis
    best = None
    for cc in (c, -c):
        R = np.stack([np.cross(cc, z), cc, z], axis=1)    # columns = eef x, y (closing), z (approach)
        ang = 0.0 if R_ref is None else float(np.arccos(np.clip((np.trace(R_ref.T @ R) - 1) / 2, -1, 1)))
        if best is None or ang < best[0]:
            best = (ang, R)
    return a, best[1]


def exposed_along_axis(f: SceneFeatures) -> float:
    a = np.asarray(f.extra["axis"], float)
    az = abs(a[2]) / np.linalg.norm(a)
    return float(f.h_e / max(az, 1e-3))


def approach_axis(ctx):
    f = ctx.feat
    from ..control.arm import R_DOWN
    a, R = _frame(f, R_DOWN)
    ctx.R_grasp, ctx.pen_axis = R, a
    tip = np.asarray(f.extra["top"], float)
    exposed = exposed_along_axis(f)
    depth = float(np.clip(exposed - TIP_REACH - RIM_CLEAR, DEPTH_MIN, DEPTH_MAX))
    ctx.info["grip_depth"] = depth
    ctx.axis_grip = tip - a * depth + grasp_offset(ctx)     # 9.6 perturbation (first attempt only; zero by default)
    pre = tip + a * (TIP_REACH + 0.01)                # fingertips just above the pen tip
    cur = ctx.obs["robot0_eef_pos"]
    high = pre[2]
    ok = yield from P.move(ctx, np.array([cur[0], cur[1], max(cur[2], high)]), P._cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from P.move(ctx, np.array([pre[0], pre[1], high]), P._cur_R(ctx), -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from P.move(ctx, np.array([pre[0], pre[1], high]), R, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from P.move(ctx, pre, R, -1.0, tol=0.005, max_steps=200))
    if not ok:
        ctx.info["fail_reason"] = "approach_unreachable"
    return ok


def descend_axis(ctx):
    ok = yield from P.move(ctx, ctx.axis_grip, ctx.R_grasp, -1.0, speed=0.3, tol=0.004, max_steps=200)
    ctx.info["descend_ok"] = bool(ok)
    return True                                       # a short stop is fine: the close check decides


def close_axis(ctx):
    pos = ctx.obs["robot0_eef_pos"].copy()
    for _ in range(ctx.cfg.control.close_steps):
        a, *_ = ctx.arm.action(ctx.obs, pos, ctx.R_grasp, 1.0)
        yield a
    w = float(ctx.obs["gripper_width"])
    ctx.info["grip_width"] = w
    # closed on something: the perceived diameter of an upright pen is still sometimes 2x too large (stereo spread), and a W-relative
    # threshold flagged real grasps as `miss` (2 of 40 SGBM episodes); the pens here are >= 6 mm
    ok = w > MISS_W
    if not ok:
        ctx.info["fail_reason"] = "miss"
    return ok


def extract(ctx):
    """Pull along the axis by the holder depth along the axis + a margin, then straight up."""
    f, a = ctx.feat, ctx.pen_axis
    H = f.extra["holder"]["height"]
    pull = H / max(a[2], 0.3) + PULL_MARGIN
    cur = ctx.obs["robot0_eef_pos"].copy()
    z0 = ctx.env.object_height()
    ok = yield from P.move(ctx, cur + a * pull, ctx.R_grasp, 1.0, speed=0.25, tol=0.01, max_steps=300)
    ctx.info["pull_rise"] = float(ctx.env.object_height() - z0)
    ctx.info["pull_reached"] = bool(ok)
    if ctx.info["pull_rise"] < 0.02:                  # the pen did not come up: jammed or slipped out of the fingers
        ctx.info["fail_reason"] = "jammed" if float(ctx.obs["gripper_width"]) > MISS_W else "slipped"
        return False
    cur = ctx.obs["robot0_eef_pos"].copy()          # then straight up, clear of the rim with margin
    yield from P.move(ctx, cur + np.array([0.0, 0.0, 0.05]), ctx.R_grasp, 1.0, speed=0.3, tol=0.01, max_steps=120)
    return True


def hold(ctx):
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


class AxialExtract(Skill):
    name = "axial_extract"
    description = ("pull a pen-like object out of a holder along its own axis: grasp the exposed part from above along the axis, "
                   "then pull; needs enough of the object above the holder rim for the fingertips")
    recovery = None

    def __init__(self, g: GripperSpec | None = None):
        self.g = g or GripperSpec()

    def executable(self, f: SceneFeatures) -> bool:
        return all(k in f.extra for k in ("axis", "top", "holder"))

    def applicable(self, f: SceneFeatures, g: GripperSpec | None, cfg) -> Applicability:
        """Formulation §2.B: exposed length (along the axis) >= fingertip reach + rim clearance + minimum grip depth; the object stands
        in a holder; grasp width inside the opening."""
        g = g or self.g
        if f.pose != "upright" or "holder" not in f.extra:
            return Applicability(False, ["not_in_holder"], {})
        m = {"exposed": exposed_along_axis(f) - EXPOSED_MIN, "width": (g.w_max - 0.005) - f.W}
        reasons = [k for k, v in m.items() if v < 0]
        return Applicability(not reasons, reasons, {k: float(v) for k, v in m.items()})

    def phases(self) -> list:
        return [("approach", approach_axis), ("descend", descend_axis), ("close", close_axis), ("extract", extract), ("hold", hold)]

"""Skill G: pinch-gather a flat cloth (docs/kumas_notlar.md).

The open hand comes down on the cloth until the fingertips press into it, the fingers close and drag the cloth between them into a
fold (the pads grip at mu 2.0, the cloth slides on the table at 0.3), then the hand lifts. A rigid-object grasp is impossible on a
1-3 mm textile: there is no edge for the fingertips; the edge slide (C) only drags the whole cloth.

Parameters theta of one attempt (all relative to the perceived cloth): the pinch point (u, v) in the cloth's principal frame, the
press depth (how far below the felt contact the hand is commanded while it closes) and the closing-axis yaw relative to the long axis.

The descent uses no cloth thickness and no height from the depth image: the open hand goes down until the vertical force estimated from
the joint torques rises by TOUCH_N over its value in free slow descent, so the hand stops on the solid ground
(or on a stack that carries the force), also on a folded cloth.

Closed loop: a failure monitor (learned GRU, thinobj/monitor/cloth.py) watches each attempt; on an alarm the attempt is abandoned,
the hand opens and rises, the cloth is perceived again and a recovery policy picks the next theta (learned success model, or the
baselines: repeat the nominal theta / random theta). Ground-truth signals (held vertices, lifted fraction) are logged for labels
and evaluation only; the controller and the monitor never see them.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

import mujoco
import numpy as np

from thinobj.control import primitives as P
from thinobj.control.arm import R_DOWN
from thinobj.env import cloth as C

TIP_BELOW_EEF = 0.009            # lowest finger point below the eef site with the hand down (Phase 9.3 calibration)
PHASES = ["approach", "descend", "close", "lift", "hold"]
LIFT_DZ = 0.12
PRESS_RANGE = (0.0, 0.004)       # commanded depth below the felt contact while closing (m)
TOUCH_N = 6.0                    # rise of the estimated vertical force that ends the descent (N)
BLOCKED_W = 0.015                # opening at the end of the close phase that no gathered cloth reaches: something rigid is in between
FLOOR_DZ = 0.010                 # no contact this far below the nominal table: stop (no solid ground)
UV_RANGE = 0.06                  # |u|, |v| <= this from the perceived centre (m)


@dataclass
class Theta:
    u: float = 0.0               # along the cloth's long axis (m)
    v: float = 0.0               # along the short axis (m)
    press: float = 0.0035        # m below the felt contact (tools/run_cloth_final.sh: 89 vs 82 of 100 with 2 mm)
    yaw: float = 0.0             # closing axis relative to the long axis (rad)

    def vec(self):
        return np.array([self.u, self.v, self.press, np.cos(2 * self.yaw), np.sin(2 * self.yaw)])   # yaw has period pi

    def as_dict(self):
        return {k: float(v) for k, v in asdict(self).items()}


def random_theta(rng) -> Theta:
    return Theta(u=rng.uniform(-UV_RANGE, UV_RANGE), v=rng.uniform(-UV_RANGE, UV_RANGE), press=rng.uniform(*PRESS_RANGE),
                 yaw=rng.uniform(-np.pi / 2, np.pi / 2))


def _Rz(a):
    return np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])


def target_of(per: dict, th: Theta, table_z: float):
    """World pinch point, hand orientation and nominal eef height (fingertips on the table; the descent ends on the felt contact)."""
    ax = np.array([np.cos(per["yaw"]), np.sin(per["yaw"])])
    nr = np.array([-ax[1], ax[0]])
    xy = per["center"] + th.u * ax + th.v * nr
    # R_DOWN closes the fingers along world x; rotate the hand so the closing axis is at (cloth yaw + theta yaw)
    a = per["yaw"] + th.yaw
    a = (a + np.pi / 2) % np.pi - np.pi / 2                          # the hand is symmetric under pi: keep the wrist turn small
    R = _Rz(a) @ R_DOWN
    z = table_z + TIP_BELOW_EEF
    return xy, R, z


def local_top(per: dict, xy, r: float = 0.02) -> float:
    pts = per.get("pts")
    if pts is None or len(pts) == 0:
        return per["top"]
    near = np.linalg.norm(pts[:, :2] - xy, axis=1) < r
    return float(np.percentile(pts[near, 2], 95)) if near.sum() >= 5 else 0.0


def vertical_force(ctx) -> float:
    """Upward force on the hand (N) from the joint torques and the arm's own dynamics model (as O_F_ext_hat_K on a real Panda)."""
    env = ctx.env
    m, d = env.sim.model._model, env.sim.data._data
    r = env.robots[0]
    site = r.eef_site_id["right"] if isinstance(r.eef_site_id, dict) else r.eef_site_id
    dof = np.asarray(r._ref_joint_vel_indexes)
    J = np.zeros((6, m.nv))
    mujoco.mj_jacSite(m, d, J[:3], J[3:], site)
    return -float(np.linalg.lstsq(J[:, dof].T, np.ravel(ctx.obs["joint_torques"]) - d.qfrc_bias[dof], rcond=None)[0][2])


def observe(ctx, phase: int, grip: float, tgt) -> np.ndarray:
    """X features of one step (what the controller can observe): phase one-hot, gripper command, gripper width, joint torques,
    eef position relative to the attempt target, eef height above the table, estimated vertical force / 10 N."""
    o = ctx.obs
    ph = np.zeros(len(PHASES), np.float32)
    ph[phase] = 1
    return np.concatenate([ph, [grip, float(np.ravel(o["gripper_width"])[0])], np.ravel(o["joint_torques"]), o["robot0_eef_pos"] - tgt,
                           [o["robot0_eef_pos"][2] - ctx.env.table_z, vertical_force(ctx) / 10]]).astype(np.float32)


def ground_truth(env) -> np.ndarray:
    return np.array([C.held_vertices(env), C.lifted_fraction(env)], np.float32)


def attempt(ctx, safety, per: dict, th: Theta, monitor=None, confirm: int = 3):
    """One pinch attempt. Generator of actions; returns dict(result, X, G, alarm_step, alarm_class).
    result: lifted | alarm | unsafe | no_ground (nothing solid felt) | unstable (simulation error: not a robot failure) | done (finished without the lift criterion)."""
    env = ctx.env
    zt = env.table_z
    xy, R, z = target_of(per, th, zt)
    tgt = np.array([xy[0], xy[1], z])
    X, G = [], []
    if monitor is not None:
        monitor.reset()
    run_cls, run_len = 0, 0
    felt = {}

    def descend():
        """Down until solid contact is felt; tgt[2] becomes the contact height."""
        free = []
        for _ in range(250):
            p, f = ctx.obs["robot0_eef_pos"], vertical_force(ctx)
            if len(free) >= 13 and f - np.median(free[5:13]) > TOUCH_N:     # fixed zero: a sliding one follows a slow contact
                felt.update(z=float(p[2] - zt - TIP_BELOW_EEF), n=f)
                tgt[2] = p[2]
                return
            if p[2] < zt + TIP_BELOW_EEF - FLOOR_DZ:
                return
            slow = p[2] <= zt + 0.05
            if slow:
                free.append(f)
            yield ctx.arm.action(ctx.obs, np.array([xy[0], xy[1], p[2] - 0.03]), R, -1.0, 0.08 if slow else 0.3)[0]

    def close():
        for _ in range(30):
            yield ctx.arm.action(ctx.obs, tgt - np.array([0, 0, th.press]), R, 1.0)[0]

    plan = [(0, lambda: P.move(ctx, np.r_[xy, zt + 0.08], R, -1.0, speed=0.6, tol=0.01, max_steps=150), -1.0),
            (1, descend, -1.0), (2, close, 1.0),
            (3, lambda: P.move(ctx, tgt + np.array([0, 0, LIFT_DZ]), R, 1.0, speed=0.25, tol=0.01, max_steps=120), 1.0),
            (4, lambda: P.hold(ctx, 20, 1.0), 1.0)]
    for phase, mk, grip in plan:
        if phase == 2 and not felt:
            return dict(result="no_ground", X=np.array(X), G=np.array(G))
        for act in mk():
            st = safety.check(env)
            if st.violated:
                return dict(result="unsafe", detail=f"{st.reason}:{st.detail or ''}"[:60], felt=felt, X=np.array(X), G=np.array(G))
            ctx.obs, *_ = env.step(act)
            x = observe(ctx, phase, grip, tgt)
            X.append(x)
            G.append(ground_truth(env))
            if phase >= 1 and (abs(x[-1]) > 15 or sum(int(w.number) for w in env.sim.data._data.warning)):   # 150 N: the simulation blew up
                return dict(result="unstable", felt=felt, X=np.array(X), G=np.array(G))
            if monitor is not None and phase >= 2:
                c = monitor.step(x)
                run_cls, run_len = (c, run_len + 1) if c == run_cls else (c, 1)
                if run_cls != 0 and run_len >= confirm:
                    return dict(result="alarm", alarm_class=int(run_cls), alarm_step=len(X) - 1, felt=felt, X=np.array(X), G=np.array(G))
            elif monitor is not None:
                monitor.step(x)
    lifted = C.lifted_fraction(env) >= 0.3 and ctx.obs["robot0_eef_pos"][2] > zt + 0.08 \
        and float(np.ravel(ctx.obs["gripper_width"])[0]) < BLOCKED_W                  # carrying a hidden rigid object is not a cloth grasp
    return dict(result="lifted" if lifted else "done", felt=felt, X=np.array(X), G=np.array(G))


def release(ctx, safety, home=None):
    """Open the hand, rise to 12 cm and go back to the start pose home = (pos, R): a hand above the cloth is in the camera view and
    its blurred depth edges were perceived as cloth (top 40 mm instead of 7 mm)."""
    cur = ctx.obs["robot0_eef_pos"].copy()
    R = P._cur_R(ctx)
    for g in (P.hold(ctx, 10, -1.0), P.move(ctx, np.r_[cur[:2], ctx.env.table_z + 0.12], R, -1.0, speed=0.5, tol=0.01, max_steps=100)):
        for act in g:
            ctx.obs, *_ = ctx.env.step(act)
    if home is not None:
        for act in P.move(ctx, home[0], home[1], -1.0, speed=0.6, tol=0.01, max_steps=200):
            ctx.obs, *_ = ctx.env.step(act)
    for _ in range(15):                                              # let the dropped cloth settle before the next look
        ctx.obs, *_ = ctx.env.step(np.r_[np.zeros(ctx.env.action_dim - 1), -1.0])


def labels(res: dict) -> np.ndarray:
    """Per-step class from the ground truth (0 normal, 1 miss, 2 slip, 3 blocked):
    blocked: the fingers cannot close (opening > BLOCKED_W at the end of the close phase); onset = 10 steps before that end.
    miss: the fingers close on nothing (no vertex between the pads at the end of the close phase); onset = the first close-phase step
          where the opening is below 10 mm with no vertex held.
    slip: something was held at the end of the close phase and is lost (no vertex held) during the lift / hold; onset = that step."""
    X, G = res["X"], res["G"]
    y = np.zeros(len(X), np.int64)
    if len(X) == 0 or res["result"] == "lifted":      # lifted by a part of the sheet between two vertices: held can be 0
        return y
    ph = X[:, :len(PHASES)].argmax(1)
    width = X[:, len(PHASES) + 1]
    held = G[:, 0]
    close = np.nonzero(ph == 2)[0]
    if len(close) == 0:
        return y
    end_close = close[-1]
    if width[end_close] > BLOCKED_W:
        y[max(close[0], end_close - 10):] = 3
        return y
    if held[end_close] == 0:
        on = [i for i in close if width[i] < 0.010 and held[i] == 0]
        y[(on[0] if on else end_close):] = 1
        return y
    later = np.nonzero((np.arange(len(X)) > end_close) & (held == 0))[0]
    if len(later):
        y[later[0]:] = 2
    return y


def run_episode(ctx, safety, rng, policy, monitor=None, max_attempts: int = 3, confirm: int = 3, retry_on: str = "alarm"):
    """Closed-loop episode: perceive, choose theta (policy(per, attempt, history) -> Theta), attempt; retry up to max_attempts.
    retry_on="alarm": only after a monitor alarm (the controller knows nothing else; an attempt that ends without a lift and without
    an alarm ends the episode as a failure). retry_on="gt": after any attempt without a lift (data collection only: uses the ground
    truth). Returns the episode log."""
    attempts = []
    success = False
    home = (ctx.obs["robot0_eef_pos"].copy(), P._cur_R(ctx))
    for k in range(max_attempts):
        per = C.perceive(ctx.env, rng, return_points=True)
        if per is None:
            attempts.append(dict(result="no_cloth"))
            break
        th = policy(per, k, attempts)
        xy, _, _ = target_of(per, th, ctx.env.table_z)
        per["local_top"] = local_top(per, xy)
        res = attempt(ctx, safety, per, th, monitor, confirm)
        res["theta"] = th.as_dict()
        res["xy"] = [float(v) for v in xy]
        res["theta_source"] = getattr(th, "source", "")
        res["per"] = {k2: (v.tolist() if isinstance(v, np.ndarray) else v) for k2, v in per.items() if k2 != "pts"}
        res["labels"] = labels(res)
        attempts.append(res)
        if res["result"] == "lifted":
            success = True
            break
        if res["result"] in ("unsafe", "unstable") or (retry_on == "alarm" and res["result"] not in ("alarm", "no_ground")):
            break
        release(ctx, safety, home)
    return dict(success=success, attempts=attempts)

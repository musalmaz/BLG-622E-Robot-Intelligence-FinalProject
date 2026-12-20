"""Roadmap I4: the MuJoCo final system (configs/final.yaml, docs/faz8_nihai_sistem.md) on the Isaac skill-C environment.

  perception   SGBM stereo (isaac/perception.py), mask from the simulator, re-measured only where MuJoCo does
  push         push-look-verify (thinobj/control/primitives.py slide, perception branch): push the computed distance, back off,
               re-measure, re-push up to push_retries times
  monitor      rule monitor (thinobj/monitor/rules.py, thresholds RULE_PARAMS of thinobj/control/recovery.py, unchanged)
  recovery     ClosedLoopFSM (thinobj/control/recovery.py): retreat + re-push / open + re-grasp, budget, one replan
Conditions (`ClCfg`): open_loop (perceive once, no verify / grasp check / recovery), no_recovery (verify, no ClosedLoopFSM),
rule (verify + rule monitor + recovery), fsm (verify + recovery from primitive failures only).
Copied, not imported: thinobj imports robosuite / mujoco, not installed in the Isaac venv."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field, replace

import numpy as np

import skill_c as C
from perception import PerceptionError, perceive

PUSH, ALIGN, INSERT, CLOSE = 0, 1, 2, 3
CLASSES = ["none", "no_contact", "overshoot", "miss", "grasp_fail"]


@dataclass
class ClCfg:
    """MuJoCo values: thinobj/config.py ControlCfg / PerceptionCfg / RecoveryCfg."""
    perception: str = "sgbm"               # sgbm | oracle
    monitor: str = "rule"                  # rule | learned | none
    model: str = "data/monitor/gru_sgbm.pt"   # learned: MuJoCo weights trained on SGBM data (configs/final.yaml)
    recovery_on: bool = True
    open_loop: bool = False
    push_retries: int = 4
    push_min_travel: float = 0.015
    push_follow_offset_thin: float = 0.007
    regrasp_via_push: bool = True      # Isaac: after a grasp failure re-measure from a clear view and re-push if the overhang
                                       # is short (the object fell back onto the table), instead of re-grasping at the old estimate
    regrasp_goal_step: float = 0.005    # Isaac: each grasp failure raises the overhang goal (capped by the COM limit) and the
                                        # re-entry then asks for the full goal: the grasp failed at the current overhang
    shape_lock: bool = False           # Isaac: keep the shape class of the first (unoccluded) estimate (rigid object)
    thin_threshold: float = 0.0        # MuJoCo 0.0025: below it the pusher rides over the object and drags it by friction
                                       # (follow offset 7 mm). In Isaac the tips hit the edge and flicked the object off the
                                       # table (9/10 at 2 mm, I4 pilot); user decision 2026-12-12: push every thickness by its edge
    push_gain: float = 0.9
    verify_frac: float = 0.8
    push_contact_gap: float = 0.0087
    # per-state step limits (MuJoCo: state_timeout * 3 = 450 for every state). User decision 2026-12-12, Isaac only:
    # push: one attempt (move in, push, back off, re-measure) takes 150-200 steps, 450 did not fit the 1 + push_retries attempts
    #   (push_timeout -> recovery re-push loops in the I4 pilot) -> 250 per attempt;
    # align: the 90-degree reorientations outside the edge take 120-150 steps each; after a recovery (open_and_back first) the
    #   state ran past 450 (align_timeout on every re-grasp) -> 900
    push_steps_per_attempt: int = 250
    align_timeout: int = 900
    confirm: int = 5
    max_per_type: int = 2
    max_total: int = 4
    replans: int = 1
    cooldown: int = 30
    abort_on_overshoot: bool = False
    rule: dict = field(default_factory=lambda: dict(behind=0.03, sweep=0.0, moved=0.004, n_sweeps=2, n_lost=10,
                                                    miss_margin=0.0, gf_margin=0.003))


# ------------------------------------------------------------------------------------------------ context with perception
class PCtx(C.Ctx):
    def __init__(self, env, rig, cl: ClCfg, seed):
        super().__init__(env)
        self.rig, self.cl = rig, cl
        self.rng = np.random.default_rng(seed)
        self._state, self._full_px, self.fresh = None, None, True
        self.n_perceive = 0
        self.push_log = []
        self._shape = None
        self.goal_bonus = 0.0

    def _perceive(self):
        self.n_perceive += 1
        hint = self._shape if self.cl.shape_lock else None
        return perceive(self.rig, self.rng, source="sgbm", shape_hint=hint)

    def state(self, refresh=True):
        """thinobj/control/fsm.py Ctx.state: a new estimate is accepted only if the mask has >= 90 % of the first (unoccluded)
        mask's pixels; otherwise the last accepted estimate is kept (fresh=False)."""
        if self.cl.perception == "oracle":
            self._state, self.fresh = self.env.object_state(), True
            return self._state
        if self.cl.open_loop and self._state is not None:
            refresh = False
        if self._state is None or refresh:
            self.fresh = False
            try:
                for k in range(5 if self._state is None else 1):
                    try:
                        new = self._perceive()
                        break
                    except PerceptionError:
                        if k == 4 or self._state is not None:
                            raise
                if self._full_px is None:
                    self._full_px = new.extra["mask_px"]
                    self._shape = new.shape
                    self._state, self.fresh = new, True
                elif new.extra["mask_px"] >= 0.9 * self._full_px:
                    self._state, self.fresh = new, True
                else:
                    self.info["occluded_frames"] = self.info.get("occluded_frames", 0) + 1
            except PerceptionError:
                if self._state is None:
                    raise
                self.info["perception_fallbacks"] = self.info.get("perception_fallbacks", 0) + 1
        return self._state


def hold(ctx, n, grip):
    pos, R, _ = ctx.env.tcp()
    pos = pos.copy()
    for _ in range(n):
        ctx.env.step(pos, R, grip)
        yield


# ------------------------------------------------------------------------------------------------ primitives
def _true_summary(t, xs):
    return dict(x=float(t.pos[0]), y=float(t.pos[1]), yaw=float(t.yaw), size=[float(v) for v in t.size],
                pinch_x=float(t.best_pinch()[0]), depth_at_est_x=None if t.upper_y(xs) is None else float(t.upper_y(xs) - t.edge_y))


def look(ctx: PCtx):
    """Measure from a clear view: if the estimate is not fresh (arm in the view), move back and up and measure again."""
    s = ctx.state(refresh=True)
    for _ in range(3):
        if ctx.fresh:
            break
        cur = ctx.env.tcp()[0]
        yield from C.move(ctx, cur + np.array([0, -0.04, 0.05]), C.cur_R(ctx), 1.0, tol=0.02, max_steps=40)
        s = ctx.state(refresh=True)
    return s


def slide_verify(ctx: PCtx):
    """thinobj/control/primitives.py slide(), perception branch (push-look-verify)."""
    c, cl = ctx.cfg, ctx.cl
    yield from hold(ctx, 15, 1.0)                           # let the object settle after reset, then measure
    if ctx.push_log and not cl.open_loop:                   # re-entry (recovery): look again first, push only if needed
        s = yield from look(ctx)
        goal = min(c.overhang_grip + ctx.goal_bonus, s.back_extent() - c.overhang_max_com)
        xs, depth = s.best_pinch()
        ctx.push_log.append(dict(reentry=True, depth=depth, goal=goal, fresh=bool(ctx.fresh),
                                 true_depth=ctx.env.object_state().best_pinch()[1]))
        if not ctx.fresh:                                   # object not back in view: lost (fell off the table in the grasp)
            ctx.info["fail_reason"] = "object_lost"
            return False
        if depth >= (1.0 if ctx.goal_bonus > 0 else cl.verify_frac) * goal:
            ctx.info.update(overhang=depth, pinch_x=xs, verify_depth=depth)
            return True
    for attempt in range(1 + (0 if cl.open_loop else cl.push_retries)):
        s = ctx.state(refresh=True)
        pt = c.perturb
        x0 = s.pos[0] + pt.push_dx
        z = s.table_z + c.push_height + pt.push_dz
        push_step, push_speed = c.push_step * pt.push_speed_scale, min(c.push_speed * pt.push_speed_scale, 1.0)
        start = np.array([x0, s.pos[1] - s.back_extent() - 0.020, z])
        th = -np.deg2rad(c.push_tilt_deg)
        R_push = np.array([[1, 0, 0], [0, np.cos(th), -np.sin(th)], [0, np.sin(th), np.cos(th)]]) @ C.R_DOWN
        ok = yield from C.move_safe(ctx, start, R_push, 1.0, tol=0.006)
        if not ok:
            ctx.info["fail_reason"] = "push_unreachable"
            return False
        y_cmd = ctx.env.tcp()[0][1]
        goal = min(c.overhang_grip + ctx.goal_bonus, s.back_extent() - c.overhang_max_com)
        ctx.info["overhang_goal"] = goal
        _, depth0 = s.best_pinch()
        follow = cl.push_follow_offset_thin if s.thickness < cl.thin_threshold else s.back_at(s.pos[0]) + cl.push_contact_gap
        # Isaac deviation: MuJoCo used back_extent() (corner extent); for a rotated box the face at x0 is closer, so the
        # pusher stopped short of the object and repeated pushes made no progress (pilot 4).
        y_eef0 = ctx.env.tcp()[0][1]
        y_stop = max(s.pos[1] + cl.push_gain * max(goal - depth0, 0.0) - follow, y_eef0 + cl.push_min_travel) + pt.push_extra
        reached = False
        for _ in range(300):
            if ctx.env.tcp()[0][1] >= y_stop:
                reached = True
                break
            y_cmd += push_step
            ctx.env.step(np.array([x0, y_cmd, z]), R_push, 1.0, speed=push_speed)
            ctx.info["push_steps"] = ctx.info.get("push_steps", 0) + 1
            yield
        y_reached = ctx.env.tcp()[0][1]
        if not reached:
            ctx.info["fail_reason"] = "push_timeout"
            return False
        if cl.open_loop:                                     # object assumed in front of the pusher
            y_obj = float(ctx.env.tcp()[0][1] + follow)
            ctx._state = replace(s, pos=np.array([s.pos[0], y_obj, s.pos[2]]))
            return True
        cur = ctx.env.tcp()[0]
        away = np.array([cur[0], cur[1] - 0.04, s.table_z + c.transit_dz])
        yield from C.move(ctx, away, C.R_DOWN, 1.0, tol=0.01, max_steps=80)
        for _ in range(3):
            s = ctx.state(refresh=True)
            if ctx.fresh:
                break
            yield from C.move(ctx, away + np.array([0, -0.04, 0.05]), C.R_DOWN, 1.0, tol=0.02, max_steps=40)
        xs, depth = s.best_pinch()
        ctx.info.update(overhang=depth, pinch_x=xs, verify_depth=depth, push_attempts=attempt + 1)
        ctx.push_log.append(dict(depth0=depth0, goal=goal, y_stop=float(y_stop), y_reached=float(y_reached), depth=depth,
                                 fresh=bool(ctx.fresh), true_depth=ctx.env.object_state().best_pinch()[1],
                                 est=dict(x=float(s.pos[0]), y=float(s.pos[1]), yaw=float(s.yaw), size=[float(v) for v in s.size],
                                          pinch_x=float(xs)),
                                 true=_true_summary(ctx.env.object_state(), xs)))
        if ctx.fresh and depth >= (1.0 if ctx.goal_bonus > 0 else cl.verify_frac) * goal:
            return True
        if s.pos[1] > s.edge_y - c.overhang_max_com:
            ctx.info["fail_reason"] = "com_past_edge"
            return False
    ctx.info["fail_reason"] = "push_verify_failed"
    return False


def close_checked(ctx: PCtx):
    """close(), with the open-loop baseline's 'no grasp check'."""
    ok = yield from C.close(ctx)
    return True if ctx.cl.open_loop else ok


SKILL = [("push", slide_verify), ("align", C.align), ("insert", C.insert), ("close", close_checked), ("lift", C.lift),
         ("hold", C.hold_grasp)]


def unwind_pinch(ctx):
    """Reverse of align(): open, slide out past the edge, rise to rot_dz, rotate R_PINCH -> R_MID -> R_DOWN there.
    Rotating at transit height above the table (open_and_back + retreat_push) hit the table (7/50 safety stops, pilot 8)."""
    c = ctx.cfg
    yield from hold(ctx, 10, -1.0)
    cur = ctx.env.tcp()[0].copy()
    out = np.array([cur[0], max(cur[1], ctx.env.edge_y) + 0.06, cur[2] + 0.01])
    yield from C.move(ctx, out, C.cur_R(ctx), -1.0, tol=0.01, max_steps=80)
    rot_pos = np.array([cur[0], max(cur[1], ctx.env.edge_y) + 0.10, c.table_z + c.rot_dz])
    yield from C.move(ctx, rot_pos, C.cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    yield from C.move(ctx, rot_pos, ctx.env.yawed(C.R_MID, rot_pos[:2]), -1.0, tol=0.01, max_steps=200)
    yield from C.move(ctx, rot_pos, C.R_DOWN, 1.0, tol=0.01, max_steps=200)
    return True


def _chain(*gens):
    for g in gens:
        yield from g
    return True


def retreat_push(ctx):
    cur = ctx.env.tcp()[0].copy()
    top = ctx.cfg.table_z + ctx.cfg.transit_dz
    yield from C.move(ctx, np.array([cur[0], cur[1], top]), C.cur_R(ctx), 1.0, tol=0.01, max_steps=60)
    cur = ctx.env.tcp()[0].copy()
    yield from C.move(ctx, np.array([cur[0], cur[1] - 0.05, top]), C.cur_R(ctx), 1.0, tol=0.01, max_steps=60)
    return True


def open_and_back(ctx):
    yield from hold(ctx, 10, -1.0)
    cur = ctx.env.tcp()[0].copy()
    yield from C.move(ctx, cur + np.array([0, 0.04, 0]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=60)
    cur = ctx.env.tcp()[0].copy()
    yield from C.move(ctx, cur + np.array([0, 0, 0.03]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=40)
    return True


def classify_failure(state, reason):
    if reason == "com_past_edge":
        return "overshoot"
    if state == "push":
        return "no_contact"
    if state in ("align", "insert", "close"):
        return "miss"
    return "grasp_fail"


# ------------------------------------------------------------------------------------------------ rule monitor
class RuleMonitor:
    """thinobj/monitor/rules.py on the signals it reads: phase, p_valid, p_fresh, grip_width, eef_y, p_y, p_thick."""

    def __init__(self, p: dict):
        self.p = p
        self.reset()

    def reset(self):
        self.was_behind, self.py_ref, self.sweeps, self.lost = False, None, 0, 0

    def step(self, x) -> int:
        p = self.p
        ph, valid, gw = x["phase"], x["p_valid"], x["grip_width"]
        self.lost = self.lost + 1 if (valid and ph <= 1 and not x["p_fresh"]) else 0
        if self.lost >= p["n_lost"]:
            return 2
        if ph == PUSH and valid:
            ey, py = x["eef_y"], x["p_y"]
            if self.py_ref is None or abs(py - self.py_ref) > p["moved"]:
                self.py_ref, self.sweeps, self.was_behind = py, 0, False
            if ey < self.py_ref - p["behind"]:
                self.was_behind = True
            elif self.was_behind and ey > self.py_ref + p["sweep"]:
                self.was_behind, self.sweeps = False, self.sweeps + 1
            if self.sweeps >= p["n_sweeps"]:
                return 1
        elif ph == CLOSE and valid and gw < x["p_thick"] - p["miss_margin"]:
            return 3
        elif ph >= 4 and valid and gw < x["p_thick"] - p["gf_margin"]:
            return 4
        return 0


# ------------------------------------------------------------------------------------------------ learned monitor (GRU)
# thinobj/monitor/{dataset,learned}.py, copied (torch only). Raw step vector X (32) as thinobj/data/signals.py X_NAMES:
# phase, act0-6, grip_width, tau0-6, eef xyz + quat (xyzw), p_valid, p_fresh, p_thick, p_x, p_y, p_yaw, p_sig_thick, p_overhang,
# p_edge_dist. Isaac stand-ins: act = the equivalent robosuite OSC action (ThinEdgeEnv.last_act); tau = PhysX projected joint
# forces (home pose: tau1 -10.8 / tau3 17.2 N m vs the MuJoCo training means -11.2 / 17.3); eef = TCP.
WINDOW, STALE_CAP, PTIME_CAP, PH_OH = 16, 60, 200, 6
XI = {n: i for i, n in enumerate(["phase"] + [f"act{i}" for i in range(7)] + ["grip_width"] + [f"tau{i}" for i in range(7)]
                                 + ["eef_x", "eef_y", "eef_z", "eef_qx", "eef_qy", "eef_qz", "eef_qw"]
                                 + ["p_valid", "p_fresh", "p_thick", "p_x", "p_y", "p_yaw", "p_sig_thick", "p_overhang",
                                    "p_edge_dist"])}


def mat2quat_xyzw(R):
    tr = np.trace(R)
    if tr > 0:
        S = np.sqrt(tr + 1.0) * 2
        q = [(R[2, 1] - R[1, 2]) / S, (R[0, 2] - R[2, 0]) / S, (R[1, 0] - R[0, 1]) / S, 0.25 * S]
    elif R[0, 0] > R[1, 1] and R[0, 0] > R[2, 2]:
        S = np.sqrt(1.0 + R[0, 0] - R[1, 1] - R[2, 2]) * 2
        q = [0.25 * S, (R[0, 1] + R[1, 0]) / S, (R[0, 2] + R[2, 0]) / S, (R[2, 1] - R[1, 2]) / S]
    elif R[1, 1] > R[2, 2]:
        S = np.sqrt(1.0 + R[1, 1] - R[0, 0] - R[2, 2]) * 2
        q = [(R[0, 1] + R[1, 0]) / S, 0.25 * S, (R[1, 2] + R[2, 1]) / S, (R[0, 2] - R[2, 0]) / S]
    else:
        S = np.sqrt(1.0 + R[2, 2] - R[0, 0] - R[1, 1]) * 2
        q = [(R[0, 2] + R[2, 0]) / S, (R[1, 2] + R[2, 1]) / S, 0.25 * S, (R[1, 0] - R[0, 1]) / S]
    q = np.array(q)
    # sign: the task orientations are ~180 deg rotations (qw ~ 0, sign arbitrary); the training data has qy < 0
    # (means qx 0.42, qy -0.75, qw 0.00)
    return -q if q[1] > 0 else q


def raw_x(fsm):
    env, ctx = fsm.ctx.env, fsm.ctx
    tcp, R, _ = env.tcp()
    tau = env.robot.get_dof_projected_joint_forces().numpy()[0][:7]
    x = [float(fsm.idx)] + list(getattr(env, "last_act", np.zeros(7))) + [env.gripper_width()] + list(tau) + list(tcp) \
        + list(mat2quat_xyzw(R))
    s = ctx._state
    if s is not None:
        x += [1.0, float(ctx.fresh), s.thickness, s.pos[0], s.pos[1], s.yaw, s.extra.get("sig_t", 0.0), s.best_pinch()[1],
              s.edge_y - s.pos[1]]
    else:
        x += [0.0, 0.0] + [np.nan] * 7
    return np.asarray(x, np.float32)


class Counters:
    def __init__(self):
        self.stale, self.ptime, self.ph = 0, 0, -1

    def update(self, x):
        valid, fresh, ph = x[XI["p_valid"]] > 0.5, x[XI["p_fresh"]] > 0.5, int(x[XI["phase"]])
        self.stale = self.stale + 1 if (valid and not fresh) else 0
        self.ptime = self.ptime + 1 if ph == self.ph else 0
        self.ph = ph
        return [min(self.stale, STALE_CAP) / STALE_CAP, min(self.ptime, PTIME_CAP) / PTIME_CAP]


def _core_features(X):
    ph = X[:, XI["phase"]].astype(int).clip(0, PH_OH - 1)
    oh = np.eye(PH_OH, dtype=np.float32)[ph]
    valid = X[:, XI["p_valid"]:XI["p_valid"] + 1]
    perc = np.nan_to_num(X[:, XI["p_fresh"]:])
    base = np.concatenate([X[:, XI["act0"]:XI["tau6"] + 1], X[:, XI["eef_x"]:XI["eef_qw"] + 1]], 1)
    kin = np.concatenate([X[:, XI["eef_x"]:XI["eef_z"] + 1], X[:, XI["grip_width"]:XI["grip_width"] + 1]], 1)
    dkin = np.diff(kin, axis=0, prepend=kin[:1])
    dper = np.diff(perc, axis=0, prepend=perc[:1])
    return np.concatenate([oh, valid, perc, base, dkin * 20, dper * 20], 1).astype(np.float32)


class LearnedMonitor:
    """thinobj/monitor/learned.py LearnedMonitor (streaming), gate_stale 5."""

    def __init__(self, path, gate_stale=5, mask_torque=False):
        import torch
        import torch.nn as nn
        self.torch = torch
        d = torch.load(path, map_location="cpu", weights_only=False)
        m = d["meta"]

        class WindowGRU(nn.Module):
            def __init__(self, d_in, hidden=64, n_cls=5):
                super().__init__()
                self.rnn = nn.GRU(d_in, hidden, batch_first=True)
                self.head = nn.Sequential(nn.Linear(hidden, hidden), nn.ReLU(), nn.Linear(hidden, n_cls))

            def forward(self, x):
                return self.head(self.rnn(x)[0][:, -1])
        assert m["arch"] == "gru"
        self.model = WindowGRU(m["d_in"], m["hidden"]).eval()
        self.model.load_state_dict(d["state"])
        self.mean, self.std, self.gate_stale, self.mask_torque = d["mean"], d["std"], gate_stale, mask_torque
        self.reset()

    def reset(self):
        self.buf, self.prev, self.counters = [], None, Counters()

    def step(self, x) -> int:
        if self.mask_torque:
            x = x.copy()
            x[XI["tau0"]:XI["tau6"] + 1] = 0.0
        row = x[None]
        core = _core_features(np.concatenate([self.prev, row]) if self.prev is not None else row)[-1]
        f = np.concatenate([core, np.array(self.counters.update(x), np.float32)])
        self.prev = row
        self.buf.append(f)
        w = self.buf[-WINDOW:]
        w = [w[0]] * (WINDOW - len(w)) + w
        with self.torch.no_grad():
            t = self.torch.from_numpy((np.stack(w) - self.mean) / self.std).float()[None]
            c = int(self.model(t).argmax(1))
        return 0 if (c == 2 and self.counters.stale < self.gate_stale) else c


# ------------------------------------------------------------------------------------------------ FSM (StrategyFSM + ClosedLoopFSM)
PUSH_FIELDS = ("push_dx", "push_dz", "push_speed_scale", "push_extra")
GRASP_FIELDS = ("pinch_dx", "pinch_dy", "pinch_dz", "grip_cmd", "lift_speed")


class FSM:
    """One `step()` = one control step. Priority: safety > failure (monitor alarm / primitive failure) > progress."""

    def __init__(self, ctx: PCtx, states=SKILL):
        self.ctx, self.cl, self.states = ctx, ctx.cl, list(states)
        cl = self.cl
        self.closed = cl.recovery_on and not cl.open_loop
        self.monitor = None
        if self.closed and cl.monitor == "rule":
            self.monitor = RuleMonitor(cl.rule)
        elif self.closed and cl.monitor == "learned":
            self.monitor = _learned(cl.model)
            self.monitor.reset()
        self.alarm_steps = 0                                 # steps on which the (unconfirmed) monitor output was a failure class
        self.idx, self.gen, self.steps_in_state = -1, None, 0
        self.done, self.result, self.retreating = False, None, False
        self.counts, self.total, self.replans, self.flagged = {}, 0, 0, False
        self.log, self.t, self.trace = [], 0, []
        self._cur = self._run = self._cool = 0
        self._advance()

    # -- transitions
    def _advance(self):
        self.idx += 1
        self.steps_in_state = 0
        if self.idx >= len(self.states):
            self.done, self.result = True, "success"
            return
        self.gen = self.states[self.idx][1](self.ctx)
        self.trace.append((self.ctx.env.steps, self.states[self.idx][0]))

    def jump(self, idx, pre=None):
        self.idx, self.steps_in_state = idx, 0
        fn = self.states[idx][1]

        def chain():
            if pre is not None:
                yield from pre
            return (yield from fn(self.ctx))
        self.gen = chain()
        self.trace.append((self.ctx.env.steps, '>' + self.states[idx][0]))

    def finish(self, result):
        self.done, self.result = True, result

    # -- recovery (ClosedLoopFSM)
    def _reset_monitor(self):
        if self.monitor is not None:
            self.monitor.reset()
        self._cur = self._run = 0
        self._cool = self.cl.cooldown

    def _handle(self, ftype, source) -> bool:
        cl = self.cl
        if ftype == "overshoot":
            if source == "monitor" and not cl.abort_on_overshoot:
                if not self.flagged:
                    self.flagged = True
                    self.log.append(dict(step=self.t, type=ftype, source=source, action="flag_unrecoverable"))
                return False
            self.log.append(dict(step=self.t, type=ftype, source=source, action="abort_unrecoverable"))
            self.finish("fail:overshoot_unrecoverable")
            return True
        n = self.counts.get(ftype, 0)
        if n >= cl.max_per_type or self.total >= cl.max_total:
            if self.replans >= cl.replans:
                self.log.append(dict(step=self.t, type=ftype, source=source, action="budget_exhausted"))
                if source == "monitor":
                    self.finish(f"fail:{ftype}_budget")
                    return True
                return False
            self.replans += 1
            self.log.append(dict(step=self.t, type=ftype, source=source, action="replan"))
            self._nominal(PUSH_FIELDS + GRASP_FIELDS)
            self.jump(PUSH, retreat_push(self.ctx))
            self.counts, self.total = {}, 0
            self._reset_monitor()
            return True
        self.counts[ftype] = n + 1
        self.total += 1
        self._nominal(PUSH_FIELDS if ftype == "no_contact" else GRASP_FIELDS)
        if ftype == "no_contact":
            self.jump(PUSH, retreat_push(self.ctx))
            action = "retreat_and_repush"
        else:
            if cl.regrasp_via_push:
                self.ctx.goal_bonus += cl.regrasp_goal_step
                self.jump(PUSH, unwind_pinch(self.ctx))
                action = "open_remeasure_regrasp"
            else:
                self.jump(ALIGN, open_and_back(self.ctx))
                action = "open_realign_regrasp"
        self.log.append(dict(step=self.t, type=ftype, source=source, action=action))
        self._reset_monitor()
        return True

    def _nominal(self, fields):
        """thinobj/control/recovery.py: injected execution errors are transient; the corrected skill runs nominally."""
        pt, d = self.ctx.cfg.perturb, C.Perturb()
        for f in fields:
            setattr(pt, f, getattr(d, f))

    def _recover(self, name, reason):
        if reason == "object_lost":                       # nothing to recover: the episode ends as fail:object_lost
            return False
        return self.closed and not self.retreating and self._handle(classify_failure(name, reason), f"primitive:{name}:{reason}")

    def _alarm(self, ftype):
        ph = self.idx
        if ftype in ("no_contact", "overshoot") and ph != PUSH:
            return
        if ftype in ("miss", "grasp_fail") and ph < INSERT:
            return
        self._handle(ftype, "monitor")

    def _signals(self):
        s, env = self.ctx._state, self.ctx.env
        return dict(phase=self.idx, p_valid=s is not None, p_fresh=self.ctx.fresh, grip_width=env.gripper_width(),
                    eef_y=float(env.tcp()[0][1]), p_y=float(s.pos[1]) if s is not None else np.nan,
                    p_thick=float(s.thickness) if s is not None else np.nan)

    def _limit(self, name):
        cl = self.cl
        if name == "push":
            return cl.push_steps_per_attempt * (1 + (0 if cl.open_loop else cl.push_retries))
        if name == "align":
            return cl.align_timeout
        return self.ctx.cfg.state_timeout * 3

    # -- one control step
    def step(self) -> bool:
        """Runs one control step. False when finished."""
        if self.done:
            return False
        self.t += 1
        env = self.ctx.env
        if not self.retreating and env.safety_reason:
            self.retreating, self.gen = True, C.retreat(self.ctx)
            self.safety_reason = env.safety_reason
            env.cfg.safety = False                           # no re-trigger while retreating
        name = "retreat" if self.retreating else self.states[self.idx][0]
        while True:
            self.steps_in_state += 1
            if not self.retreating and self.steps_in_state > self._limit(name):
                if self._recover(name, f"{name}_timeout"):
                    if self.done:
                        return False
                    name = self.states[self.idx][0]
                    continue
                self.finish(f"fail:{name}_timeout")
                return False
            try:
                next(self.gen)
                break
            except PerceptionError:
                self.finish("fail:perception")
                return False
            except StopIteration as e:
                ok = bool(e.value)
                if self.retreating:
                    env.cfg.safety = True
                    self.finish(f"safety:{self.safety_reason}")
                    return False
                if not ok:
                    reason = self.ctx.info.pop("fail_reason", name)
                    if self._recover(name, reason):
                        if self.done:
                            return False
                        name = self.states[self.idx][0]
                        continue
                    self.finish(f"fail:{reason}")
                    return False
                self._advance()
                if self.done:
                    return False
                name = self.states[self.idx][0]
        # monitor on the state after this step (MuJoCo records the previous step at the start of the next: same sequence)
        if self.monitor is not None and not self.retreating:
            c = self.monitor.step(raw_x(self) if isinstance(self.monitor, LearnedMonitor) else self._signals())
            self.alarm_steps += c != 0
            self._run = self._run + 1 if (c != 0 and c == self._cur) else (1 if c != 0 else 0)
            self._cur = c
            if self._cool > 0:
                self._cool -= 1
            elif self._run >= self.cl.confirm:
                self._alarm(CLASSES[c])
                if self.done:
                    return False
        return True


_MONITORS = {}


def _learned(path):
    if path not in _MONITORS:
        _MONITORS[path] = LearnedMonitor(path)
    return _MONITORS[path]


def run_episode(env, rig, cl: ClCfg, seed: int, max_steps: int = 2400, on_step=None, reset=True):
    if reset:                                    # reset=False: the scene is already set (isaac/e2e.py)
        env.reset(seed)
    ctx = PCtx(env, rig, cl, seed)
    try:
        fsm = FSM(ctx)
        while env.steps < max_steps and fsm.step():
            if on_step:
                on_step(fsm)
        result = fsm.result or "fail:max_steps"
    except PerceptionError:
        fsm, result = None, "fail:perception"
    finally:
        env.cfg.safety = True
    ok = bool(env.success())
    if result == "success" and not ok:
        result = "fail:hold"
    log = fsm.log if fsm is not None else []
    trace = fsm.trace if fsm is not None else []
    s = ctx._state
    return dict(success=ok, result=result, steps=env.steps, seed=seed, f_table_peak=env.f_table_peak,
                f_other_peak=env.f_other_peak, f_spikes=env.f_spikes, push_log=ctx.push_log, n_perceive=ctx.n_perceive, log=log, trace=trace,
                n_corrections=sum(1 for l in log if l["action"] not in ("abort_unrecoverable", "budget_exhausted",
                                                                          "flag_unrecoverable")),
                n_alarms=sum(1 for l in log if l["source"] == "monitor"),
                alarm_steps=getattr(fsm, "alarm_steps", 0),
                p_thick_err_mm=None if s is None else 1000 * (s.thickness - env.object_state().thickness),
                **env.obj_info, **{k: v for k, v in ctx.info.items() if isinstance(v, (int, float, str, bool))})


CONDITIONS = {
    "open_loop": dict(open_loop=True, recovery_on=False, monitor="none"),
    "no_recovery": dict(recovery_on=False, monitor="none"),
    "fsm": dict(recovery_on=True, monitor="none"),
    "rule": dict(recovery_on=True, monitor="rule"),
    "learned": dict(recovery_on=True, monitor="learned"),
}


def make_cl(cond, **kw):
    return ClCfg(**{**CONDITIONS[cond], **kw})


__all__ = ["ClCfg", "make_cl", "run_episode", "CONDITIONS", "asdict"]

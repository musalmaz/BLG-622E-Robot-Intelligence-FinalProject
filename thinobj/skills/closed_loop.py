"""Phase 9.6: closed loop for the Phase 9 skills (direct pinch, rim lift, axial extraction).

Failure sources:
  * the skill's own checks: a phase returns False (miss, dropped, slipped, jammed, lift, unreachable approach, timeout)
  * a rule monitor on an observable signal: while the object should be held (lift / extract / hold), the gripper opening falls below
    half of its value right after closing for CONFIRM steps in a row = the grasp is lost (`grasp_lost`), detected before the skill's own
    end-of-hold check
Correction: open the gripper, back off up, re-measure the scene (new perception), re-check applicability and select again (the object
may now need another skill, or none: then the episode ends `fail:<reason>_infeasible`), restart the selected skill from its first phase.
Budget: `max_retries` restarts per episode. Safety violations stay terminal (as in StrategyFSM).
Like Phase 6, a deliberate grasp error injected on the first attempt (ctx.grasp_offset) is transient: the restart uses the new
measurement without it."""
from __future__ import annotations

import numpy as np

from . import applicable_skills, probe_features, select_priority
from ..control import primitives as P
from ..control.fsm import StrategyFSM

HOLD_PHASES = ("lift", "extract", "hold")
CONFIRM = 5
LOST_FRAC = 0.5


class SkillLoop:
    """Drop-in for StrategyFSM in the step loop (step(), done, result, states, idx, log)."""

    def __init__(self, ctx, skills: dict, skill: str, max_retries: int = 2, on_event=lambda *a, **k: None, monitor: bool = True,
                 seed: int = 0, reselect: bool = True):
        self.ctx, self.skills, self.skill, self.reselect = ctx, skills, skill, reselect
        self.max_retries, self.on_event, self.use_monitor, self.seed = max_retries, on_event, monitor, seed
        self.retries = 0
        self.log = []                        # dict(step, attempt, source, reason, action, skill)
        self.t = 0
        self.gen = None                      # recovery motion in progress
        self.done, self.result = False, None
        self._start(skill)

    # ---- StrategyFSM-like interface
    states = property(lambda s: s.inner.states)
    idx = property(lambda s: s.inner.idx)

    def _start(self, skill):
        self.skill = skill
        self.inner = StrategyFSM(self.ctx, self.skills[skill].phases(), self.on_event)
        self.w_closed, self.lost_run = None, 0

    def _phase(self):
        i = self.inner.idx
        return self.inner.states[i][0] if 0 <= i < len(self.inner.states) else "done"

    def _monitor(self):
        """Rule: grasp lost while it should be held (observable gripper opening only)."""
        if not self.use_monitor or self.inner.done:
            return None
        ph = self._phase()
        w = float(self.ctx.obs["gripper_width"])
        if ph in HOLD_PHASES:
            if self.w_closed is None:
                self.w_closed = w
            self.lost_run = self.lost_run + 1 if w < LOST_FRAC * self.w_closed else 0
            if self.lost_run >= CONFIRM:
                return "grasp_lost"
        return None

    def step(self):
        if self.done:
            return None
        self.t += 1
        if self.gen is not None:                              # recovery motion
            try:
                return next(self.gen)
            except StopIteration:
                self.gen = None
                self._restart()
                if self.done:
                    return None
        alarm = self._monitor()
        if alarm:
            return self._fail("monitor", alarm)
        act = self.inner.step()
        if act is not None:
            return act
        res = self.inner.result or ""
        if res == "success" or not res.startswith("fail:"):
            self.done, self.result = True, res                # success, or a safety stop (terminal)
            return None
        return self._fail("skill", res[5:])

    def _fail(self, source, reason):
        if self.retries >= self.max_retries:
            self.log.append(dict(step=self.t, attempt=self.retries + 1, source=source, reason=reason, action="budget_exhausted",
                                 skill=self.skill))
            self.done, self.result = True, f"fail:{reason}"
            return None
        self.retries += 1
        self.log.append(dict(step=self.t, attempt=self.retries, source=source, reason=reason, action="reopen_backoff_remeasure",
                             skill=self.skill))
        self.ctx.grasp_offset = None                          # the injected error is transient
        self.gen = self._backoff()
        return self.step()

    def _backoff(self):
        ctx = self.ctx
        yield from P.hold(ctx, 10, -1.0)
        cur = ctx.obs["robot0_eef_pos"].copy()
        R = P._cur_R(ctx)
        yield from P.move(ctx, cur + np.array([0.0, 0.0, 0.08]), R, -1.0, speed=0.5, tol=0.01, max_steps=80)
        for _ in range(15):                                   # let the object settle before measuring
            a, *_ = ctx.arm.action(ctx.obs, ctx.obs["robot0_eef_pos"].copy(), R, -1.0)
            yield a

    def _restart(self):
        ctx = self.ctx
        try:
            f = probe_features(ctx, self.seed + 1000 * self.retries)
        except Exception as ex:                                # perception failed: nothing to act on
            self.log[-1]["remeasure"] = f"error:{type(ex).__name__}"
            self.done, self.result = True, "fail:remeasure"
            return
        ctx.feat = f
        app = applicable_skills(self.skills, f, ctx.cfg)
        nxt = select_priority(app) if self.reselect else self.skill     # forced skill (scene x skill matrix): restart the same one
        self.log[-1]["reselected"] = nxt
        self.log[-1]["applicable"] = {n: ap.reasons for n, ap in app.items()}
        if nxt is None:
            self.done, self.result = True, f"fail:{self.log[-1]['reason']}_infeasible"
            return
        self.skills[nxt].configure(ctx.cfg, f)
        self._start(nxt)

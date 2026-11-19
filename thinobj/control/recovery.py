"""Phase 6: closed-loop correction. A rule-based planner on top of StrategyFSM.

Priority per step: safety (StrategyFSM) > failure > progress.
Failure sources (both count against the same attempt budget):
  * the failure monitor (ablation.monitor = rule | learned): an alarm = same class predicted `confirm` steps in a row
  * the primitives themselves reporting failure / timing out (`StrategyFSM.on_fail`), mapped to a failure type by state
Correction table (failure type -> action):
  no_contact (push phase)       back the pusher off and up, restore nominal execution parameters (push height / lateral offset /
                                speed / extra travel), re-measure, push again
  miss, grasp_fail (insert..)   open the gripper, back out of the table edge, restore nominal pinch parameters (position, depth,
                                grip command, lift speed), re-measure, align / insert / close / lift again
  overshoot (push phase)        UNRECOVERABLE: the object is over the edge / on the floor (107 of 113 labelled overshoots).
                                A monitor alarm is only flagged (recovery.abort_on_overshoot=true ends the episode instead: it saves
                                steps but a false alarm on a would-be success is final); a primitive reporting com_past_edge aborts
Budget: `max_per_type` attempts per failure type and `max_total` per episode; then one `replan` (restart the strategy from the push with
every execution parameter nominal); then the episode ends with fail:<type>_budget.
Assumption (stated in docs/faz6_notlar.md): the corrective motions restore the NOMINAL execution parameters, i.e. the injected
execution errors (cfg.perturb) are transient and do not recur after the correction; the experiment tests detection -> decision ->
correction, not the physics of removing a persistent bias."""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Callable

import numpy as np

from . import primitives as P
from .fsm import StrategyFSM
from ..config import PerturbCfg
from ..data.signals import StepRecorder
from ..monitor.dataset import CLASSES

PUSH_FIELDS = ("push_dx", "push_dz", "push_speed_scale", "push_extra")
GRASP_FIELDS = ("pinch_dx", "pinch_dy", "pinch_dz", "grip_cmd", "lift_speed")
PH_PUSH, PH_ALIGN, PH_INSERT = 0, 1, 2


def _nominal(pert, fields):
    d = PerturbCfg()
    return replace(pert, **{k: getattr(d, k) for k in fields})


def retreat_push(ctx):
    """Pusher up and back (-y) from where it is, gripper closed as in the push."""
    cur = ctx.obs["robot0_eef_pos"].copy()
    top = ctx.env.table_z + ctx.cfg.control.transit_dz
    yield from P.move(ctx, np.array([cur[0], cur[1], top]), P._cur_R(ctx), 1.0, tol=0.01, max_steps=60)
    cur = ctx.obs["robot0_eef_pos"].copy()
    yield from P.move(ctx, np.array([cur[0], cur[1] - 0.05, top]), P._cur_R(ctx), 1.0, tol=0.01, max_steps=60)
    return True


def open_and_back(ctx):
    """Open the gripper, back out of the table edge (+y), then rise a little."""
    yield from P.hold(ctx, 10, -1.0)
    cur = ctx.obs["robot0_eef_pos"].copy()
    yield from P.move(ctx, cur + np.array([0, 0.04, 0]), P._cur_R(ctx), -1.0, tol=0.01, max_steps=60)
    cur = ctx.obs["robot0_eef_pos"].copy()
    yield from P.move(ctx, cur + np.array([0, 0, 0.03]), P._cur_R(ctx), -1.0, tol=0.01, max_steps=40)
    return True


# state name / failure reason -> failure type
def classify_failure(state: str, reason: str) -> str:
    if reason in ("com_past_edge",):
        return "overshoot"
    if state == "push":
        return "no_contact"
    if state in ("align", "insert", "close"):
        return "miss"
    return "grasp_fail"             # lift, hold


@dataclass(frozen=True)
class RecoverySpec:
    """Phase 9: what the closed loop needs to know about a skill's phase list. The monitor classes stay the same five
    (dataset.CLASSES); each skill says which phases they are valid in and where a correction restarts."""
    push_phase: int                                  # restart point of `no_contact` / replan (the pre-grasp manipulation)
    align_phase: int                                 # restart point of `miss` / `grasp_fail`
    insert_phase: int                                # monitor `miss` / `grasp_fail` alarms are ignored before this phase
    classify: Callable[[str, str], str]              # (state name, primitive failure reason) -> failure type
    retreat_push: Callable                           # ctx -> motion generator before re-pushing
    open_and_back: Callable                          # ctx -> motion generator before re-grasping
    push_fields: tuple = PUSH_FIELDS
    grasp_fields: tuple = GRASP_FIELDS


EDGE_SLIDE_RECOVERY = RecoverySpec(PH_PUSH, PH_ALIGN, PH_INSERT, classify_failure, retreat_push, open_and_back)


class ClosedLoopFSM:
    """Drop-in for StrategyFSM (step(), idx, done, result, states). Needs no change in the caller loop: the previous step's
    observation/action are recorded at the start of the next `step()` (ctx.obs is updated by the caller after env.step)."""

    def __init__(self, ctx, strategy, monitor=None, on_event=lambda *a, **k: None, replanner=None, spec=None):
        self.ctx, self.monitor, self.replanner = ctx, monitor, replanner
        self.spec = spec or EDGE_SLIDE_RECOVERY
        self.inner = StrategyFSM(ctx, strategy, on_event)
        self.inner.on_fail = self._on_fail
        rc = ctx.cfg.recovery
        self.rc = rc
        self.rec = StepRecorder(ctx.env, ctx.cfg) if monitor is not None else None
        self.counts = {}
        self.total = 0
        self.replans = 0
        self.flagged = False
        self.log = []                      # dict(step, type, source, action)
        self.t = 0
        self._pending = None
        self._cur, self._run, self._cool = 0, 0, 0
        if monitor is not None:
            monitor.reset()

    # ---- StrategyFSM interface
    idx = property(lambda s: s.inner.idx)
    done = property(lambda s: s.inner.done)
    result = property(lambda s: s.inner.result)
    states = property(lambda s: s.inner.states)

    def step(self):
        if self.inner.done:
            return None
        self.t += 1
        if self.monitor is not None and self._pending is not None:
            act, ph = self._pending
            x = self.rec.record(self.ctx.obs, act, ph, self.ctx._state, self.ctx.fresh)[0]
            c = self.monitor.step(x)
            self._run = self._run + 1 if (c != 0 and c == self._cur) else (1 if c != 0 else 0)
            self._cur = c
            if self._cool > 0:
                self._cool -= 1
            elif self._run >= self.rc.confirm and not self.inner.retreating:
                self._alarm(CLASSES[c])
                if self.inner.done:
                    return None
        ph = self.inner.idx
        act = self.inner.step()
        self._pending = None if act is None else (act, ph)
        return act

    # ---- failure handling
    def _alarm(self, ftype):
        ph, sp = self.inner.idx, self.spec
        if ftype == "no_contact" and ph != sp.push_phase:
            return
        if ftype == "overshoot" and ph != sp.push_phase:  # (the perception is also stale while the arm occludes the object later on)
            return
        if ftype in ("miss", "grasp_fail") and ph < sp.insert_phase:
            return
        self._handle(ftype, "monitor")

    def _on_fail(self, fsm, state, reason):
        return self._handle(self.spec.classify(state, reason), f"primitive:{state}:{reason}")

    def _reset_monitor(self):
        if self.monitor is not None:
            self.monitor.reset()
        self._cur = self._run = 0
        self._cool = self.rc.cooldown
        self._pending = None

    def _handle(self, ftype, source) -> bool:
        """Install a correction. True = handled (the FSM continues or is finished); False = nothing done (caller fails normally)."""
        n = self.counts.get(ftype, 0)
        if ftype == "overshoot":
            if source == "monitor" and not self.rc.abort_on_overshoot:
                if not self.flagged:                 # nothing can be corrected; do not act on a possibly false alarm
                    self.flagged = True
                    self.log.append(dict(step=self.t, type=ftype, source=source, action="flag_unrecoverable"))
                return False
            self.log.append(dict(step=self.t, type=ftype, source=source, action="abort_unrecoverable"))
            self.inner.finish("fail:overshoot_unrecoverable")
            return True
        if n >= self.rc.max_per_type or self.total >= self.rc.max_total:
            if self.replans >= self.rc.replans:
                self.log.append(dict(step=self.t, type=ftype, source=source, action="budget_exhausted"))
                if source == "monitor":
                    self.inner.finish(f"fail:{ftype}_budget")
                    return True
                return False
            self.replans += 1
            self.log.append(dict(step=self.t, type=ftype, source=source, action="replan"))
            self.ctx.cfg.perturb = PerturbCfg()
            if self.replanner is not None:                      # Phase 7: the high-level planner may pick another strategy
                p = self.replanner.replan(ftype)
                if p is not None:
                    self.log[-1]["strategy"] = p.strategy
            self.inner.jump(self.spec.push_phase, self.spec.retreat_push(self.ctx) if self.ctx.obs is not None else None)
            self.counts, self.total = {}, 0
            self._reset_monitor()
            return True
        self.counts[ftype] = n + 1
        self.total += 1
        if ftype == "no_contact":
            self.ctx.cfg.perturb = _nominal(self.ctx.cfg.perturb, self.spec.push_fields)
            self.inner.jump(self.spec.push_phase, self.spec.retreat_push(self.ctx))
            action = "retreat_and_repush"
        else:
            self.ctx.cfg.perturb = _nominal(self.ctx.cfg.perturb, self.spec.grasp_fields)
            self.inner.jump(self.spec.align_phase, self.spec.open_and_back(self.ctx))
            action = "open_realign_regrasp"
        self.log.append(dict(step=self.t, type=ftype, source=source, action=action))
        self._reset_monitor()
        return True


class MaskedMonitor:
    """Ablation wrapper (ablation.use_torque / use_gripper_width = false): the hidden signals are replaced by a constant before the
    monitor sees them (inference-time masking, the learned model is NOT retrained). NaN comparisons are false, so the rule monitor's
    gripper-width rules (miss / grasp_fail) are switched off; the learned one gets 0 (NaN would poison the GRU)."""

    def __init__(self, inner, no_torque, no_width, nan):
        from ..data.signals import XI
        self.inner = inner
        self.idx = ([XI[f"tau{i}"] for i in range(7)] if no_torque else []) + ([XI["grip_width"]] if no_width else [])
        self.val = np.nan if nan else 0.0

    def reset(self):
        self.inner.reset()

    def step(self, x):
        x = np.array(x, copy=True)
        x[self.idx] = self.val
        return self.inner.step(x)

    def __getattr__(self, k):
        return getattr(self.inner, k)


def make_monitor(cfg):
    kind = cfg.ablation.monitor
    if kind == "none":
        return None
    if kind == "rule":
        from ..monitor.rules import RuleMonitor
        from ..monitor.rules import RuleParams
        m = RuleMonitor(RuleParams(**RULE_PARAMS))
    else:
        from ..monitor.learned import load
        m = load(cfg.recovery.model, gate_stale=cfg.recovery.gate_stale)[0]
    a = cfg.ablation
    if not (a.use_torque and a.use_gripper_width):
        m = MaskedMonitor(m, not a.use_torque, not a.use_gripper_width, nan=(kind == "rule"))
    return m


# thresholds fitted on the train split by eval_monitor.py (see results/faz5/monitor_eval_gru.json "rule_params")
RULE_PARAMS = dict(behind=0.03, sweep=0.0, moved=0.004, n_sweeps=2, n_lost=10, miss_margin=0.0, gf_margin=0.003)


def make_fsm(ctx, strategy, on_event=lambda *a, **k: None, replanner=None, spec=None):
    """StrategyFSM when ablation.recovery_on is false, ClosedLoopFSM otherwise. `replanner` (Phase 7): on the closed-loop `replan` the
    high-level planner is asked for a new strategy. `strategy`: a STRATEGIES name or (Phase 9) a skill's phase list; `spec`: that
    skill's RecoverySpec (default: edge slide)."""
    if not ctx.cfg.ablation.recovery_on:
        return StrategyFSM(ctx, strategy, on_event)
    return ClosedLoopFSM(ctx, strategy, make_monitor(ctx.cfg), on_event, replanner, spec)

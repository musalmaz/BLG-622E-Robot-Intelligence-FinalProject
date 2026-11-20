"""Phase 9.6: the skill closed loop's rule monitor and retry budget (no simulator)."""
import types

import numpy as np

import thinobj.skills.closed_loop as CL


class FakeFSM:
    def __init__(self, ctx, phases, on_event=None):
        self.states = list(phases)
        self.idx, self.done, self.result = 0, False, None

    def step(self):
        return None if self.done else np.zeros(7)


def _loop(monitor=True, retries=2):
    ctx = types.SimpleNamespace(obs={"gripper_width": 0.008}, cfg=None)
    skills = {"direct_pinch": types.SimpleNamespace(phases=lambda: [("approach", None), ("close", None), ("lift", None), ("hold", None)])}
    orig = CL.StrategyFSM
    CL.StrategyFSM = FakeFSM
    try:
        return CL.SkillLoop(ctx, skills, "direct_pinch", max_retries=retries, monitor=monitor), ctx
    finally:
        CL.StrategyFSM = orig


def test_grasp_lost_needs_confirm_steps_in_a_hold_phase():
    loop, ctx = _loop()
    assert loop._monitor() is None                         # approach: not watched
    loop.inner.idx = 2                                     # lift
    assert loop._monitor() is None and loop.w_closed == 0.008
    ctx.obs["gripper_width"] = 0.003                       # below half of the closed width
    out = [loop._monitor() for _ in range(CL.CONFIRM)]
    assert out[:-1] == [None] * (CL.CONFIRM - 1) and out[-1] == "grasp_lost"
    ctx.obs["gripper_width"] = 0.008                       # recovers -> run resets
    assert loop._monitor() is None and loop.lost_run == 0


def test_monitor_off_and_budget():
    loop, ctx = _loop(monitor=False)
    loop.inner.idx = 3
    ctx.obs["gripper_width"] = 0.0
    assert all(loop._monitor() is None for _ in range(10))
    loop, _ = _loop(retries=0)
    assert loop._fail("skill", "miss") is None and loop.done and loop.result == "fail:miss"
    assert loop.log[-1]["action"] == "budget_exhausted"

"""Faz 8: ablation.use_torque / use_gripper_width hide the signals from the monitor (inference-time masking)."""
import numpy as np

from thinobj.control.recovery import MaskedMonitor
from thinobj.data.signals import X_NAMES, XI


class Spy:
    def reset(self):
        pass

    def step(self, x):
        self.x = x
        return 0


def test_masks_only_requested_signals():
    x = np.arange(len(X_NAMES), dtype=np.float32) + 1
    spy = Spy()
    MaskedMonitor(spy, True, False, nan=False).step(x)
    assert (spy.x[[XI[f"tau{i}"] for i in range(7)]] == 0).all()
    assert spy.x[XI["grip_width"]] == x[XI["grip_width"]] and x[XI["tau0"]] == XI["tau0"] + 1   # input not modified in place
    MaskedMonitor(spy, False, True, nan=True).step(x)
    assert np.isnan(spy.x[XI["grip_width"]]) and spy.x[XI["tau0"]] == x[XI["tau0"]]


def test_rule_planner_without_shape_knowledge_uses_default():
    from thinobj.planner.planner import RulePlanner, SceneInfo
    info = SceneInfo(thickness_mm=3.0, sigma_mm=0.3, shape="box", size_mm=[60, 40], edge_dist_mm=100, last_failure="none", tried=[])
    assert RulePlanner(by_shape={}).plan(info).strategy == "slide_pinch_mid"
    assert RulePlanner().plan(info).strategy == "slide_pinch_shallow"


def test_open_loop_flag_default_off_and_overridable():
    from thinobj.config import load_config
    assert load_config("configs/oracle.yaml", []).control.open_loop is False
    assert load_config("configs/oracle.yaml", ["control.open_loop=true"]).control.open_loop is True

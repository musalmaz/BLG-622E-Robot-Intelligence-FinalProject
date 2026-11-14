from thinobj.config import PerturbCfg
from thinobj.control.recovery import GRASP_FIELDS, PUSH_FIELDS, _nominal, classify_failure


def test_classify_failure():
    assert classify_failure("push", "push_verify_failed") == "no_contact"
    assert classify_failure("push", "push_timeout") == "no_contact"
    assert classify_failure("push", "com_past_edge") == "overshoot"
    assert classify_failure("align", "align_unreachable") == "miss"
    assert classify_failure("close", "close") == "miss"
    assert classify_failure("lift", "lift_timeout") == "grasp_fail"
    assert classify_failure("hold", "hold") == "grasp_fail"


def test_nominal_restores_only_the_listed_fields():
    p = PerturbCfg(push_dz=0.03, push_speed_scale=3.0, pinch_dx=0.02, grip_cmd=0.2)
    q = _nominal(p, PUSH_FIELDS)
    assert q.push_dz == 0.0 and q.push_speed_scale == 1.0 and q.pinch_dx == 0.02 and q.grip_cmd == 0.2
    r = _nominal(p, GRASP_FIELDS)
    assert r.pinch_dx == 0.0 and r.grip_cmd == 1.0 and r.push_dz == 0.03

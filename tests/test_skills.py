"""Phase 9.0: skill interface (no simulator)."""
import numpy as np

from thinobj.config import load_config
from thinobj.control.fsm import STRATEGIES
from thinobj.control.recovery import EDGE_SLIDE_RECOVERY, PH_ALIGN, PH_INSERT, PH_PUSH, ClosedLoopFSM, classify_failure
from thinobj.perception.state import ObjectState
from thinobj.skills import GripperSpec, features_from_state, make_skills, select_priority

CFG = load_config("configs/final.yaml")


def _box(y, hx=0.034, hy=0.042, yaw=0.0, t=0.005):
    return ObjectState(pos=np.array([0.0, y, 0.8 + t / 2]), yaw=yaw, thickness=t, shape="box", size=(hx, hy), edge_y=0.3, table_z=0.8)


def test_final_config_has_the_c_parameters():
    assert CFG.control.strategy == "slide_pinch" and CFG.control.overhang_mode == "feedback" and CFG.control.overhang_grip == 0.02
    assert CFG.ablation.perception == "stereo" and CFG.perception.stereo_method == "sgbm" and CFG.ablation.monitor == "rule"


def test_edge_slide_is_the_phase8_system():
    sk = make_skills()["edge_slide"]
    assert sk.phases() == list(STRATEGIES["slide_pinch"])
    assert sk.recovery is EDGE_SLIDE_RECOVERY
    assert (sk.recovery.push_phase, sk.recovery.align_phase, sk.recovery.insert_phase) == (PH_PUSH, PH_ALIGN, PH_INSERT)
    assert sk.recovery.classify is classify_failure
    import copy
    cfg = copy.deepcopy(load_config("configs/oracle.yaml"))
    sk.configure(cfg)
    assert cfg.control.overhang_mode == "feedback" and cfg.control.overhang_grip == GripperSpec().l_c == 0.02


def test_features_from_state():
    f = features_from_state(_box(0.24))
    assert np.isclose(f.L, 0.084) and np.isclose(f.W, 0.068) and np.isclose(f.h_e, 0.005)
    assert np.isclose(f.d_edge, 0.06) and np.isclose(f.back_extent, 0.042) and f.cross_section == "flat"
    d = ObjectState(pos=np.array([0.0, 0.24, 0.8]), yaw=0.0, thickness=0.002, shape="disk", size=(0.03,), edge_y=0.3, table_z=0.8)
    assert np.isclose(features_from_state(d).L, 0.06)


def test_edge_slide_applicability():
    skills = make_skills()
    sk = skills["edge_slide"]
    ok = sk.applicable(features_from_state(_box(0.24)), None, CFG)
    assert ok.ok and not ok.reasons
    # too short for the overhang range (a coin: 20 mm radius -> o_max 18 mm < l_c 20 mm)
    coin = ObjectState(pos=np.array([0.0, 0.24, 0.8]), yaw=0.0, thickness=0.002, shape="disk", size=(0.010,), edge_y=0.3, table_z=0.8)
    a = sk.applicable(features_from_state(coin), None, CFG)
    assert not a.ok and a.reasons == ["overhang_range"]
    # pusher start out of reach (the elbow-limit region of the old Broad band)
    far = sk.applicable(features_from_state(_box(0.16)), None, CFG)
    assert not far.ok and "reach" in far.reasons
    # blocked edge
    f = features_from_state(_box(0.24))
    f.edge_blocked = True
    assert sk.applicable(f, None, CFG).reasons == ["edge_blocked"]
    # selector: edge slide when applicable, None (infeasible) otherwise
    assert select_priority({"edge_slide": ok}) == "edge_slide"
    assert select_priority({"edge_slide": a}) is None


def test_phase8_objects_are_edge_slide_applicable():
    """Every object of the Phase 8 pools (scale 0.85-1.15, any yaw) at the env's placement range (ThinLift._load_model: books
    d in [r + 5 mm, min(r + 25 mm, hy - 0.17 - r)], disks the raw edge_dist_range) passes phi_C."""
    sk = make_skills()["edge_slide"]
    c = CFG.env.thin
    hy = c.table_size[1] / 2
    for k in (0.85, 1.15):
        hx_, hy_ = np.array(c.book_half_xy) * k
        r = float(np.hypot(hx_, hy_))
        d0 = max(c.edge_dist_range[0], r + 0.005)
        for yaw in np.linspace(0, np.pi, 7):
            for d in (d0, max(d0, min(d0 + 0.02, hy - 0.17 - r))):
                assert sk.applicable(features_from_state(_box(hy - d, hx_, hy_, yaw=yaw)), None, CFG).ok
            for d in c.edge_dist_range:
                disk = ObjectState(pos=np.array([0.0, hy - d, 0.8]), yaw=0.0, thickness=0.002, shape="disk", size=(c.disk_radius * k,),
                                   edge_y=hy, table_z=0.8)
                assert sk.applicable(features_from_state(disk), None, CFG).ok


def test_closed_loop_default_spec():
    assert ClosedLoopFSM.__init__.__defaults__[-1] is None      # spec=None -> EDGE_SLIDE_RECOVERY (Phase 6-8 behaviour)

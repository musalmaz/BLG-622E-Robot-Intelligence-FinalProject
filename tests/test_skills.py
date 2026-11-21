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


def _pen_feat(d_mm=8, yaw=0.3, pose="lying"):
    from thinobj.skills import SceneFeatures
    t = d_mm / 1000
    return SceneFeatures(shape="pen", cross_section="cylinder", pose=pose, L=0.14, W=t, t=t, h_e=t, pos=(0.0, 0.22, 0.8 + t / 2), yaw=yaw,
                         d_edge=0.08, back_extent=0.07, edge_y=0.3, source="sim")


def test_direct_pinch_grasp_pose_and_applicability():
    from thinobj.skills.direct_pinch import _wrap_half_pi, grasp_pose, grasp_width
    sk = make_skills()["direct_pinch"]
    f = _pen_feat(yaw=2.0)
    xy, phi = grasp_pose(f)
    assert np.allclose(xy, [0.0, 0.22]) and -np.pi / 2 <= phi <= np.pi / 2 and np.isclose(np.cos(2 * phi), np.cos(4.0))
    assert grasp_width(f) == 0.008
    assert np.isclose(_wrap_half_pi(np.pi), 0.0) and np.isclose(_wrap_half_pi(-np.pi / 2 - 0.1), np.pi / 2 - 0.1)
    g = GripperSpec()
    assert g.h_min("cylinder") == 0.002 and g.h_min("flat") == 0.007
    assert sk.applicable(_pen_feat(d_mm=2), None, CFG).ok
    assert sk.applicable(_pen_feat(d_mm=1), None, CFG).reasons == ["h_e"]
    assert "pose_upright" in sk.applicable(_pen_feat(d_mm=8, pose="upright"), None, CFG).reasons
    # flat objects: below 7 mm the edge slide (C), from 7 mm the direct pinch (A) under the fixed priority
    for t, want in ((0.002, "edge_slide"), (0.005, "edge_slide"), (0.007, "direct_pinch"), (0.010, "direct_pinch")):
        flat = features_from_state(_box(0.24, hx=0.03, hy=0.035, t=t))
        app = {n: s.applicable(flat, None, CFG) for n, s in make_skills().items()}
        assert select_priority(app) == want, (t, app)
    # 9.8: short flat objects (coin, small card) are pinched from 2-3 mm; a 1 mm coin and a 2 mm 40 mm card are not
    assert g.h_min("flat", 0.025) == 0.0018 and g.h_min("flat", 0.040) == 0.0028 and g.h_min("flat", 0.060) == 0.007
    for hx, hy, t, ok in ((0.0125, 0.0125, 0.002, True), (0.0125, 0.0125, 0.001, False), (0.020, 0.0125, 0.003, True),
                          (0.020, 0.0125, 0.002, False), (0.03, 0.035, 0.003, False)):
        flat = features_from_state(_box(0.24, hx=hx, hy=hy, t=t))
        assert sk.applicable(flat, None, CFG).ok == ok, (hx, hy, t, sk.applicable(flat, None, CFG))


def test_edge_slide_not_for_rods():
    a = make_skills()["edge_slide"].applicable(_pen_feat(d_mm=1), None, CFG)
    assert "cross_section_cylinder" in a.reasons
    app = {n: s.applicable(_pen_feat(d_mm=1), None, CFG) for n, s in make_skills().items()}
    assert select_priority(app) is None                     # a 1 mm rod: no skill applies -> reported infeasible


def _plate_feat(lip_top=0.025, lip_to_edge=0.008, R=0.10):
    from thinobj.skills import SceneFeatures
    y = 0.3 - lip_to_edge - R
    return SceneFeatures(shape="plate", cross_section="flat", pose="lying", L=2 * R, W=2 * R, t=0.003, h_e=lip_top, pos=(0.0, y, 0.8),
                         yaw=0.0, d_edge=0.3 - y, back_extent=R, edge_y=0.3, source="sim",
                         extra={"plate_radius": R, "rim_slope": np.deg2rad(20)})


def test_rim_lift_applicability_and_selection():
    from thinobj.skills.rim_lift import GAP_MIN, LIP_EDGE_MAX, LIP_T_ASSUMED
    skills = make_skills()
    sk = skills["rim_lift"]
    assert sk.applicable(_plate_feat(), None, CFG).ok
    assert sk.applicable(_plate_feat(lip_top=GAP_MIN + LIP_T_ASSUMED - 0.002), None, CFG).reasons == ["lip_gap"]
    assert sk.applicable(_plate_feat(lip_to_edge=LIP_EDGE_MAX + 0.01), None, CFG).reasons == ["lip_to_edge"]
    assert sk.applicable(_pen_feat(), None, CFG).reasons == ["no_lip"]
    app = {n: s.applicable(_plate_feat(), None, CFG) for n, s in skills.items()}
    assert "plate" in app["direct_pinch"].reasons and select_priority(app) == "rim_lift"


def _holder_feat(exposed_vertical=0.05, tilt_deg=20.0, d_mm=8):
    from thinobj.skills import SceneFeatures
    t = np.deg2rad(tilt_deg)
    axis = [np.sin(t), 0.0, np.cos(t)]
    return SceneFeatures(shape="pen", cross_section="cylinder", pose="upright", L=0.14, W=d_mm / 1000, t=d_mm / 1000,
                         h_e=exposed_vertical, pos=(0.0, 0.25, 0.89), yaw=0.0, d_edge=0.05, back_extent=0.004, edge_y=0.3, source="sim",
                         extra={"axis": axis, "top": [0.0, 0.25, 0.8 + 0.09 + exposed_vertical],
                                "holder": {"center": (0.0, 0.25), "radius": 0.026, "height": 0.09}})


def test_axial_extract_frame_and_applicability():
    from thinobj.control.arm import R_DOWN
    from thinobj.skills.axial_extract import EXPOSED_MIN, _frame, exposed_along_axis
    skills = make_skills()
    sk = skills["axial_extract"]
    f = _holder_feat()
    a, R = _frame(f, R_DOWN)
    assert np.allclose(R.T @ R, np.eye(3), atol=1e-9) and np.isclose(np.linalg.det(R), 1.0)
    assert np.allclose(R[:, 2], -a) and abs(R[2, 1]) < 1e-9                 # approach down the axis, closing axis horizontal
    assert np.isclose(exposed_along_axis(f), 0.05 / np.cos(np.deg2rad(20)))
    assert sk.applicable(f, None, CFG).ok
    short = _holder_feat(exposed_vertical=(EXPOSED_MIN - 0.003) * np.cos(np.deg2rad(20)))
    assert sk.applicable(short, None, CFG).reasons == ["exposed"]
    assert sk.applicable(_pen_feat(), None, CFG).reasons == ["not_in_holder"]
    app = {n: s.applicable(f, None, CFG) for n, s in skills.items()}
    assert select_priority(app) == "axial_extract"

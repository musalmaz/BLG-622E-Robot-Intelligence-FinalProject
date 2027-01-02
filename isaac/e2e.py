"""End-to-end skill system in Isaac (the Isaac counterpart of Phase 9.8, docs/faz9_notlar.md): one scene -> scene perception (object
class) -> the class's feature measurement -> applicability check of every skill -> fixed-priority selector -> the selected skill
with its closed loop (C: rule monitor + recovery, isaac/closed_loop.py; the others: re-measure + restart, isaac/skills_ab.py).

Scene classes, as thinobj/perception/scene.py:
- pen_holder: a fixture surrounds the object (fixture identity from the simulator segmentation, as MuJoCo's fixture body names);
- cloth: the object is deformable. A 2 mm cloth lying flat cannot be told from a 2 mm rigid sheet by its geometry seen from above;
  the material comes from the simulator (the deformable-body schema of the object prim), the same assumption as the segmentation;
- plate: raised rim, the outer band of the footprint >= 6 mm above its centre (SGBM points; MuJoCo's dish test);
- flat: a lying box or disk (anything else).
The class picks the measurement (flat: perception.perceive, plate: skills_ab.perceive_plate, pen_holder / cloth: the scene's
silhouette / cloth perception). A wrong class gives a wrong or failed measurement, and that is scored as it is.
Must be imported after SimulationApp has started.
"""
from __future__ import annotations

import numpy as np

import closed_loop as CL
import skills_ab as S
from perception import PerceptionError, perceive

# formulation §3 order (fewer contacts and steps first), as thinobj/skills PRIORITY; push_rim (A2', the pushed plate) after rim_lift
# (it adds a push), cloth_pinch only applies to cloth, edge_slide last
PRIORITY = ["direct_pinch", "rim_lift", "push_rim", "axial_extract", "cloth_pinch", "edge_slide"]
# Isaac order: push_rim before rim_lift, from the Isaac skill tests (seeds 900000+, not the e2e seeds): rim_lift 2/50 on the FlatLab
# plates (no clearance under the rim for the lower finger), push_rim 42/50 (docs/isaac_beceriler_notlar.md)
PRIORITY_ISAAC = ["direct_pinch", "push_rim", "rim_lift", "axial_extract", "cloth_pinch", "edge_slide"]
ORDERS = {"formulation": PRIORITY, "isaac": PRIORITY_ISAAC}
# learned edge-pinch skill L (isaac/skill_learn.py, docs/isaac_nonflat_notlar.md): runs on the rigid lying classes in place of the
# hand-written edge skills. "learned": flat and plate classes -> L; "learned_flat": flat -> L, plate keeps the isaac order (push_rim)
LEARNED_CLASSES = {"learned": ("flat", "plate"), "learned_flat": ("flat",)}
for _k in LEARNED_CLASSES:
    ORDERS[_k] = PRIORITY_ISAAC
L_POLICY = "data/learn/l3.pt"
L_ROUND = ""                    # round-level model (learn_policy.RoundQ, data/learn/round.pt); off: no end-to-end gain (685 vs 686 of 720, e2e_v4)
L_ATTEMPTS = 2                  # a second attempt from the new state if the object is still lying on the table (as I5's re-grasp)
_policy = _round = None
# pen_holder: share of the object's pixels inside the fixture's image bounding box (set from --classify-only, docs/isaac_e2e_notlar.md)
FIX_IN_MIN = 0.3
# plate vs flat: the outline (rim) height. Plates: lip 22-28 mm above the table; the flat objects of these scenes <= 12 mm. MuJoCo's dish
# test (outer band of the SGBM points >= 6 mm above the centre) failed here: the uniform plate centres gave no or wrong SGBM points
# (Plate2/5/6: 7 of 15 plates read as flat), and stray SGBM points made 2 of 53 books "plates" (55-62 mm heights)
PLATE_OUTLINE_MIN = 0.014        # median outline, 302 saved scenes with camera errors, height over the seen table plane: plates >= 18.9, others <= 8.9 mm
CLOTH_OUTLINE_MAX = 0.004        # camera-only: higher outlines are not cloth (79 cloths of the same scenes: <= 2.4 mm)


def _seg_masks(rig):
    seg = rig.ann["instance_id_segmentation"].get_data()
    ids, info = np.asarray(seg["data"]), seg["info"]["idToLabels"]

    def sel(prefix):
        return np.isin(ids, [int(i) for i, p in info.items() if str(p).startswith(prefix)])
    return sel("/World/Thin"), sel("/World/Holder")


def _right_masks(rig):
    if "right_seg" not in rig.ann:
        import omni.replicator.core as rep
        a = rep.AnnotatorRegistry.get_annotator("instance_id_segmentation")
        a.attach([rig.rp["right"]])
        rig.ann["right_seg"] = a
        for _ in range(8):
            rig.env.world.render()
    seg = rig.ann["right_seg"].get_data()
    ids, info = np.asarray(seg["data"]), seg["info"]["idToLabels"]
    return np.isin(ids, [int(i) for i, p in info.items() if str(p).startswith("/World/Thin")])


def outline_height(rig, mL, mR):
    """Height of the object's outline above the table from the two silhouettes (as skill_pen.PenEnv.perceive): the cameras are
    parallel, so the leftmost (rightmost) object pixel of a row is the same outline point in both images where the edge is steep;
    its disparity gives its depth. Returns the median of these heights (m; a plate's outline is its rim all around) and their count. Independent of the surface texture
    (SGBM read the uniform plate centres 10-20 mm too high or not at all)."""
    s, f = rig.s, rig.f_px
    cx, cy = (s.width - 1) / 2, (s.height - 1) / 2
    pL, Rc, tz = rig.cams["left"][1], rig.R, rig.env.cfg.table_z
    ext = {}
    rowsR = set(np.nonzero(mR.any(1))[0].tolist())
    for v in np.nonzero(mL.any(1))[0]:
        if v in rowsR:
            uL, uR = np.nonzero(mL[v])[0], np.nonzero(mR[v])[0]
            ext[int(v)] = (uL.min(), uL.max(), uR.min(), uR.max())
    hts = []
    for side in (0, 1):
        for v, e4 in ext.items():
            if (v - 2) not in ext or (v + 2) not in ext:
                continue
            if abs(int(ext[v - 2][side]) - int(ext[v + 2][side])) > 4 or abs(int(ext[v - 2][2 + side]) - int(ext[v + 2][2 + side])) > 4:
                continue
            if {int(e4[side]), int(e4[2 + side])} & {0, s.width - 1}:      # cut off by the image border: not the object's outline
                continue
            disp = float(e4[side]) - float(e4[2 + side])
            if disp < 5:
                continue
            dep = f * s.baseline / disp
            X3 = pL + dep * (np.array([(e4[side] - cx) / f, -(v - cy) / f, -1.0]) @ Rc.T)
            hts.append(X3[2] - tz)
    if len(hts) < 10:
        return float("nan"), len(hts)
    # the median: single wrong rows made 2 mm objects "plates" when the highest band was used (17-81 mm)
    return float(np.median(hts)), len(hts)


def _deformable(env):
    import omni.usd
    from pxr import Usd
    stage = omni.usd.get_context().get_stage()
    root = stage.GetPrimAtPath("/World/Thin")
    if not root.IsValid():
        return False
    for p in Usd.PrimRange(root):
        if any("Deformable" in str(a) for a in p.GetAppliedSchemas()):
            return True
    return False


REGISTER = True                 # camera-only: the camera pose is corrected from the table at the start of every episode (isaac/camera_reg.py)
EDGE_CHECK = True               # camera-only: is the near edge closed (isaac/edges.py)? Then no push over it
VISION = False                  # True: masks, fixture and material from the cameras (isaac/vision_client.py) instead of the simulator


def classify(env, rig):
    """-> (class, info). One capture of the overhead stereo pair."""
    rig.capture()
    obj, fix = _seg_masks(rig)
    info = dict(obj_px=int(obj.sum()), fixture_px=int(fix.sum()))
    if VISION and REGISTER and fix.sum() <= 50:                       # not in the pen scene (camera above it)
        import camera_reg
        info.update(camera_reg.apply(rig, obj))
    if obj.sum() < 50:
        return "none", info
    vlm = None
    if VISION:
        import vision_client as V
        vlm = V.select_skill(rig, obj) if V.SELECT == "vlm" else None
        info.update(vlm=vlm)
    if fix.sum() > 50:
        # fixture around the object: the object's image centre lies inside the fixture's image bounding box
        ys, xs = np.nonzero(fix)
        oy, ox = np.nonzero(obj)
        cy, cx = float(np.median(oy)), float(np.median(ox))
        inside = (oy >= ys.min()) & (oy <= ys.max()) & (ox >= xs.min()) & (ox <= xs.max())
        info.update(median_in=bool(ys.min() <= cy <= ys.max() and xs.min() <= cx <= xs.max()), in_frac=float(inside.mean()))
        # the median pixel test failed on tilted pens (the long top half outside the holder's box: 10 of 50 read as plates)
        if info["in_frac"] >= FIX_IN_MIN:
            return "pen_holder", info
    if VISION:
        # the measured rim height decides first (a lying cloth has none), then the VLM: cloth or rigid
        h_out, n_out = outline_height(rig, obj, _right_masks(rig))
        if vlm:                                                      # the VLM chooses; the height only rules out a cloth
            info.update(outline_h_mm=1000 * h_out, n_outline=n_out, word=rig.ann["instance_id_segmentation"].info.get("word"))
            sk = max(vlm, key=vlm.get)
            if sk == "B":                                            # a pen in a holder that the cameras did not find: its measurement fails, no push
                return "pen_holder", info
            return ("cloth" if sk == "G" and not h_out > CLOTH_OUTLINE_MAX else "plate" if h_out > PLATE_OUTLINE_MIN else "flat"), info
        m = V.is_cloth(rig, obj)
        info.update(outline_h_mm=1000 * h_out, n_outline=n_out, cloth_margin=m, word=rig.ann["instance_id_segmentation"].info.get("word"))
        return ("plate" if h_out > PLATE_OUTLINE_MIN else "cloth" if m > 0 and not h_out > CLOTH_OUTLINE_MAX else "flat"), info
    if _deformable(env):
        return "cloth", info
    h_out, n_out = outline_height(rig, obj, _right_masks(rig))
    info.update(outline_h_mm=1000 * h_out, n_outline=n_out)
    return ("plate" if h_out > PLATE_OUTLINE_MIN else "flat"), info


def measure_for(cls, env, rig, rng):
    """The class's feature measurement (ObjectState)."""
    if cls == "flat":
        st = perceive(rig, rng, source="sgbm")
        st.shape = "disk" if st.shape == "disk" else "box"
        return st
    if cls == "plate":
        return S.perceive_plate(rig, rng)
    if cls in ("pen_holder", "cloth"):
        if cls == "cloth" and VISION:
            from skill_cloth import ClothEnv
            return ClothEnv.perceive(env, rig, rng)
        if cls == "pen_holder" and VISION and not hasattr(env, "perceive"):
            import skill_pen
            _adopt(env, skill_pen.PenEnv)
            try:
                return env.perceive(rig, rng)
            finally:
                _release(env)
        if not hasattr(env, "perceive"):
            raise PerceptionError(f"no {cls} measurement in this scene")
        st = env.perceive(rig, rng)
        if st.shape != cls:
            raise PerceptionError(f"{cls} measurement gave {st.shape}")
        return st
    raise PerceptionError(f"class {cls}")


def edge_slide_applicable(s):
    """C on a lying rigid flat object (thinobj EdgeSlide: cross-section flat, edge reachable; h_e >= h_min is not a condition)."""
    return [] if s.shape in ("box", "disk") else [f"{s.shape}_not_flat"]


def applicability(s):
    out = {}
    for sk in PRIORITY:
        out[sk] = edge_slide_applicable(s) if sk == "edge_slide" else S.applicable(sk, s)
    return out


def select(app, order=PRIORITY):
    for sk in order:
        if not app.get(sk):
            return sk
    return None


def _home(env):
    """Between attempts: up, gripper open, back to the start pose in joint space. The straight-line motion back left the stretched arm at
    the limit of joint 4 and pushed it into the table (7 of 25 plates, e2e_vision/test_v3)."""
    import skill_c as C
    for _ in C.retreat(C.Ctx(env)):
        pass
    for _ in env.home_joints():
        pass


def _lying_on_table(env, rig):
    import skill_learn as SL
    if VISION:                                   # from the camera: the object is seen and its footprint lies inside the table edge
        o = SL.observe(rig)
        return o is not None and float(np.median(o["sgbm"]["fp"][:, 1])) < env.edge_y
    return abs(float(env.object_state().pos[2]) - env.cfg.table_z) < 0.03 and SL.tilt_deg(env) < 30


def run_learned(env, rig, seed, on_step=None, attempts=None):
    """L with the policy in L_POLICY, up to L_ATTEMPTS attempts; between attempts the gripper opens and returns to its start pose."""
    import learn_policy as LP
    import skill_learn as SL
    global _policy, _round
    if _policy is None:
        _policy = LP.Policy(L_POLICY)
        _round = LP.RoundQ(_policy, L_ROUND) if L_ROUND else None
    rng = np.random.default_rng(seed + 5)
    tries = []
    for k in range(attempts or L_ATTEMPTS):
        r = SL.run_episode(env, rig, seed + 1000 * k, lambda o: (_round.start if _round else _policy.push)(o, rng), lambda o: _policy.pinch(o, rng),
                           max_steps=env.steps + 2400, on_step=on_step, replan=_round.choose if _round else None)
        tries.append(dict(result=r["result"], a_push=r.get("a_push"), a_pinch=r.get("a_pinch"), q=dict(_policy.last)))
        _policy.last.clear()
        if r["believed"] or r["result"].startswith("safety") or k == (attempts or L_ATTEMPTS) - 1:
            break
        _home(env)
        if not _lying_on_table(env, rig):
            break
    r["retries"] = len(tries) - 1
    r["log"] = tries
    return r


def _adopt(env, kind):
    """The class's measurement and grip constants (skill_cloth.ClothEnv, skill_pen.PenEnv) in a cell that was not built for it"""
    import types
    env.perceive = types.MethodType(kind.perceive, env)
    env.LOST_W, env.GRIP_MIN_W = getattr(kind, "LOST_W", None), kind.GRIP_MIN_W


def _release(env):
    del env.perceive, env.LOST_W, env.GRIP_MIN_W


def run_cloth(env, rig, seed, asset, on_step=None, retries=2):
    """Cloth pinch in any scene (the measurement and the force estimate use the robot and the cameras only)."""
    import skill_cloth as SC
    own = hasattr(env, "perceive")
    if not own:
        _adopt(env, SC.ClothEnv)
    try:
        return S.run_skill_episode(env, rig, "cloth_pinch", seed, asset, max_retries=retries, max_steps=env.steps + 2400, on_step=on_step, reset=False)
    finally:
        if not own:
            _release(env)


CLOTH_UNSURE = -4.0             # camera-only: cloth logit margin above which "rigid" is doubtful (cloths called rigid: -0.5, -2.75)


def run_material(env, rig, seed, asset, cinfo, first, on_step=None):
    """Camera-only: cloth or rigid is a guess of the VLM. In doubt the cloth pinch goes first (it stops at the first touch; the push
    presses a cloth into the table), with its usual retries; if it fails and the object still lies on the table, the edge skill is tried.
    The other way round too: a uniform flat cloth looks like a sheet (36 of 79 called rigid with camera errors), so a thin object that the
    edge skill could not lift gets the cloth pinch."""
    m, h = cinfo.get("cloth_margin", -99.0), cinfo.get("outline_h_mm", 0.0)
    if first != "cloth_pinch" and (cinfo.get("vlm") or not (m > CLOTH_UNSURE and not h > 1000 * CLOTH_OUTLINE_MAX)):
        order = [("edge_learned", lambda: run_learned(env, rig, seed, on_step))]
        if not h > 1000 * CLOTH_OUTLINE_MAX:
            order.append(("cloth_pinch", lambda: run_cloth(env, rig, seed, asset, on_step)))
    else:
        order = [("cloth_pinch", lambda: run_cloth(env, rig, seed, asset, on_step)), ("edge_learned", lambda: run_learned(env, rig, seed, on_step))]
    r = order[0][1]()
    if len(order) > 1 and not r["believed"] and not r["result"].startswith("safety"):
        _home(env)
        if _lying_on_table(env, rig):
            log, r1 = r.get("log") or [], r["result"]
            r = order[1][1]()
            r["log"] = log + [dict(result=r1, switch=order[1][0])] + (r.get("log") or [])
    return r


def run_e2e_episode(env, rig, seed, asset, cl_cond="rule", on_step=None, force=None, order="formulation", classify_only=False):
    """Scene is reset here. force: run this skill regardless of the selector (only-C baseline)."""
    env.reset(seed, asset) if asset is not None else env.reset(seed)
    rng = np.random.default_rng(seed + 11)
    if VISION:
        import vision_client as V
        V.start_episode(rig)
    cls, cinfo = classify(env, rig)
    if VISION:
        cinfo["mask_iou"] = rig.ann["instance_id_segmentation"].ious          # the list grows with every measurement of the episode
    row = dict(seed=seed, pred_class=cls, class_info=cinfo, order=order)
    if classify_only:
        return {**env.obj_info, **row, "success": False, "result": "classify_only", "selected": None}
    try:
        st = measure_for(cls, env, rig, rng)
        app = applicability(st)
        row["applicable"] = {k: (not v) for k, v in app.items()}
        row["reasons"] = {k: v for k, v in app.items() if v}
        sk = force or select(app, ORDERS[order])
        if not force and cls in LEARNED_CLASSES.get(order, ()):
            sk = "edge_learned"
    except PerceptionError as e:
        row.update(applicable={}, reasons={"perception": str(e)})
        sk = "edge_learned" if not force and cls in LEARNED_CLASSES.get(order, ()) else force
    bar = (0.0, 0.0)
    if VISION and EDGE_CHECK and not force and sk == "edge_learned":            # the push needs a free way over the near edge
        import edges
        bar = edges.barrier(rig, _seg_masks(rig)[0])
        row["barrier_mm"] = round(1000 * bar[0], 1)
        if bar[0] > edges.CLOSED_H:
            sk = "pinch_closed"
    row["selected"] = sk
    if sk is None:
        ok = bool(env.success())
        row.update(success=ok, result="infeasible" if cls != "none" else "fail:perception", steps=env.steps)
        return {**env.obj_info, **row}
    try:
        if sk == "pinch_closed":
            r = edges.pinch_closed(env, rig, seed, asset, *bar, on_step=on_step)
        elif VISION and sk in ("edge_learned", "cloth_pinch") and cls in ("flat", "cloth"):
            r = run_material(env, rig, seed, asset, cinfo, sk, on_step=on_step)
        elif sk == "edge_learned":
            r = run_learned(env, rig, seed, on_step=on_step)
        elif sk == "edge_slide":
            r = CL.run_episode(env, rig, CL.make_cl(cl_cond), seed, on_step=on_step, reset=False)
        else:
            own = hasattr(env, "perceive") or cls != "pen_holder"
            if not own:
                import skill_pen
                _adopt(env, skill_pen.PenEnv)
            r = S.run_skill_episode(env, rig, sk, seed, asset, recovery=True, on_step=on_step, reset=False)
            if not own:
                _release(env)
    except Exception as e:                     # a skill run in a scene it was not written for (wrong class): scored as failure
        import traceback
        traceback.print_exc()
        r = dict(success=bool(env.success()), result=f"fail:error:{type(e).__name__}", steps=env.steps)
    row["f_ext_peak"] = env.f_ext_peak
    keep = ("success", "believed", "result", "steps", "retries", "log", "n_corrections", "f_table_peak", "f_other_peak", "feat_err", "touch_z", "grip_width", "drag_mm")
    row.update({k: r[k] for k in keep if k in r})
    if sk == "edge_slide" and "log" in row:
        row["log"] = [dict(source=l.get("source"), reason=l.get("reason"), action=l.get("action")) for l in row["log"]]
    return {**env.obj_info, **row}

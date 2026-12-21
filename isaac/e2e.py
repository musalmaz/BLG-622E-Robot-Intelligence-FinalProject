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
L_ATTEMPTS = 2                  # a second attempt from the new state if the object is still lying on the table (as I5's re-grasp)
_policy = None
# pen_holder: share of the object's pixels inside the fixture's image bounding box (set from --classify-only, docs/isaac_e2e_notlar.md)
FIX_IN_MIN = 0.3
# plate vs flat: the outline (rim) height. Plates: lip 22-28 mm above the table; the flat objects of these scenes <= 12 mm. MuJoCo's dish
# test (outer band of the SGBM points >= 6 mm above the centre) failed here: the uniform plate centres gave no or wrong SGBM points
# (Plate2/5/6: 7 of 15 plates read as flat), and stray SGBM points made 2 of 53 books "plates" (55-62 mm heights)
PLATE_OUTLINE_MIN = 0.017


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
    its disparity gives its depth. Returns the top band of these heights (m) and their count. Independent of the surface texture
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
            disp = float(e4[side]) - float(e4[2 + side])
            if disp < 5:
                continue
            dep = f * s.baseline / disp
            X3 = pL + dep * (np.array([(e4[side] - cx) / f, -(v - cy) / f, -1.0]) @ Rc.T)
            hts.append(X3[2] - tz)
    if len(hts) < 10:
        return float("nan"), len(hts)
    hts = np.sort(np.array(hts))
    top = hts[hts > np.percentile(hts, 97) - 0.006]
    return float(np.median(top)), len(hts)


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


def classify(env, rig):
    """-> (class, info). One capture of the overhead stereo pair."""
    rig.capture()
    obj, fix = _seg_masks(rig)
    info = dict(obj_px=int(obj.sum()), fixture_px=int(fix.sum()))
    if obj.sum() < 50:
        return "none", info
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


def _lying_on_table(env):
    import skill_learn as SL
    return abs(float(env.object_state().pos[2]) - env.cfg.table_z) < 0.03 and SL.tilt_deg(env) < 30


def run_learned(env, rig, seed, on_step=None):
    """L with the policy in L_POLICY, up to L_ATTEMPTS attempts; between attempts the gripper opens and returns to its start pose."""
    import learn_policy as LP
    import skill_c as C
    import skill_learn as SL
    global _policy
    if _policy is None:
        _policy = LP.Policy(L_POLICY)
    rng = np.random.default_rng(seed + 5)
    start = env.tcp()[0].copy()
    tries = []
    for k in range(L_ATTEMPTS):
        r = SL.run_episode(env, rig, seed + 1000 * k, lambda o: _policy.push(o, rng), lambda o: _policy.pinch(o, rng),
                           max_steps=env.steps + 2400, on_step=on_step)
        tries.append(dict(result=r["result"], a_push=r.get("a_push"), a_pinch=r.get("a_pinch"), q=dict(_policy.last)))
        _policy.last.clear()
        if r["success"] or r["result"].startswith("safety") or k == L_ATTEMPTS - 1 or not _lying_on_table(env):
            break
        ctx = C.Ctx(env)
        for _ in C.retreat(ctx):
            pass
        for _ in C.move(ctx, start, C.cur_R(ctx), -1.0, speed=0.5, tol=0.01, max_steps=200):
            pass
    r["retries"] = len(tries) - 1
    r["log"] = tries
    return r


def run_e2e_episode(env, rig, seed, asset, cl_cond="rule", on_step=None, force=None, order="formulation", classify_only=False):
    """Scene is reset here. force: run this skill regardless of the selector (only-C baseline)."""
    env.reset(seed, asset) if asset is not None else env.reset(seed)
    rng = np.random.default_rng(seed + 11)
    cls, cinfo = classify(env, rig)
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
    row["selected"] = sk
    if sk is None:
        ok = bool(env.success())
        row.update(success=ok, result="infeasible" if cls != "none" else "fail:perception", steps=env.steps)
        return {**env.obj_info, **row}
    try:
        if sk == "edge_learned":
            r = run_learned(env, rig, seed, on_step=on_step)
        elif sk == "edge_slide":
            r = CL.run_episode(env, rig, CL.make_cl(cl_cond), seed, on_step=on_step, reset=False)
        else:
            r = S.run_skill_episode(env, rig, sk, seed, asset, recovery=True, on_step=on_step, reset=False)
    except Exception as e:                     # a skill run in a scene it was not written for (wrong class): scored as failure
        import traceback
        traceback.print_exc()
        r = dict(success=bool(env.success()), result=f"fail:error:{type(e).__name__}", steps=env.steps)
    keep = ("success", "result", "steps", "retries", "log", "n_corrections", "f_table_peak", "f_other_peak")
    row.update({k: r[k] for k in keep if k in r})
    if sk == "edge_slide" and "log" in row:
        row["log"] = [dict(source=l.get("source"), reason=l.get("reason"), action=l.get("action")) for l in row["log"]]
    return {**env.obj_info, **row}

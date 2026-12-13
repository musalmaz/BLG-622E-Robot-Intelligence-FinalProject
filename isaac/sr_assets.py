"""NVIDIA SimReady assets (huggingface nvidia/simready-assets, CC-BY-4.0) in the Isaac scenes: path lookup and switching off the
assets' own physics so that a scene can make the object one rigid body (or a static fixture) of its own. Used where FlatLab has no
suitable object (user approval 2026-12-13): pens and a mug (skill_pen.py), plates with a foot ring (skills_ab.py, prefix "SR/").
"""
import glob
import os

SR_ROOT = "~/musa_work/assets/SimReady"


def sr_path(a):
    return glob.glob(os.path.join(os.path.expanduser(SR_ROOT), a, "simready_usd", f"sm_{a}_01.usd*"))[0]


def neutralise(stage, root):
    """Switch off the asset's own physics under `root`: physics variants off, instances expanded, nested rigid bodies removed,
    joints and helper geometry deactivated."""
    from pxr import Usd, UsdPhysics
    vs = stage.GetPrimAtPath(root).GetVariantSets()
    for n in ("PhysX", "MuJoCo", "Newton"):
        if vs.HasVariantSet(n):
            vs.GetVariantSet(n).SetVariantSelection("Disabled")
    while True:                                   # the meshes are instance proxies (read-only): de-instance to author colliders
        inst = [p for p in Usd.PrimRange(stage.GetPrimAtPath(root)) if p.IsInstance()]
        if not inst:
            break
        for p in inst:
            p.SetInstanceable(False)
    for p in Usd.PrimRange(stage.GetPrimAtPath(root)):
        if p.HasAPI(UsdPhysics.RigidBodyAPI):
            # removed, not disabled: a disabled body still owns the colliders below it (a static copy of the pen stayed in the mug
            # and the pen body fell through the table without colliders)
            p.RemoveAPI(UsdPhysics.RigidBodyAPI)
            if p.HasAPI(UsdPhysics.MassAPI):
                p.RemoveAPI(UsdPhysics.MassAPI)
        if p.IsA(UsdPhysics.Joint):
            p.SetActive(False)
    for p in list(Usd.PrimRange(stage.GetPrimAtPath(root))):    # helper geometry (grasp annotation curves, joint frames): it
        if p.IsValid() and (p.GetName().startswith("grasp_identifier") or p.GetName() in ("Grasp", "ReferencePrims")):
            p.SetActive(False)                                   # showed in the segmentation mask


def mesh_points(a):
    """All mesh vertices of asset `a` in its root frame (m)."""
    import numpy as np
    from pxr import Usd, UsdGeom
    st = Usd.Stage.Open(sr_path(a))
    pts = []
    for p in st.Traverse(Usd.TraverseInstanceProxies()):          # the SimReady meshes are instance proxies
        if p.IsA(UsdGeom.Mesh):
            m = UsdGeom.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            pts += [tuple(m.Transform(v)) for v in UsdGeom.Mesh(p).GetPointsAttr().Get() or []]
    return np.array(pts, float) * UsdGeom.GetStageMetersPerUnit(st)

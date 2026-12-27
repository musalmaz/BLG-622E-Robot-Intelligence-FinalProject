"""Roadmap I3: stereo perception in Isaac Sim, same pipeline as MuJoCo (configs/final.yaml, thinobj/perception/{depth,stereo}.py).

Stereo pair: two parallel cameras 12 cm apart, 45 deg vertical field of view, 640 x 480, looking from the -x side of the table
(centre (-0.55, 0.20, 1.10) -> (0, 0.2, 0.8)). Depth from OpenCV SGBM (block 3, 3-way), object mask from the simulator (as
MuJoCo's default mask_source=sim), table plane by RANSAC, thickness = median height of the object's top face above the plane,
footprint and shape (box / disk) from the minimum area rectangle and the hull fill ratio.

The pure functions below are copies of thinobj/perception/{stereo,depth}.py (sgbm_depth, backproject, fit_plane_ransac and the
body of perceive_depth): that package imports robosuite (thinobj/perception/state.py), which is not installed here.
Must be imported after SimulationApp has started.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from scipy import ndimage

from skill_c import ObjectState

REPO = Path(__file__).resolve().parents[1]
WOOD = REPO / "thinobj/env/assets/table_wood.png"       # same table texture as the MuJoCo scene (table_style=wood)


class PerceptionError(RuntimeError):
    pass


@dataclass
class StereoSetup:
    pos: tuple = (-0.55, 0.20, 1.10)      # pair centre (configs/final.yaml stereo_pos)
    target: tuple = (0.0, 0.2, 0.8)       # stereo_target
    baseline: float = 0.12
    fovy_deg: float = 45.0
    width: int = 640
    height: int = 480
    # SGBM / estimation (thinobj DepthCfg + StereoCfg defaults used by the final system)
    block: int = 3
    mode: str = "hh"           # MuJoCo used 3way; in Isaac 3way read objects 0.5 mm too thin (bias -0.47 mm vs rendered depth,
                               # 100 scenes), hh: bias -0.03 mm, RMSE 0.65 -> 0.51 mm (results/isaac/i3/perception_b3_hh.json)
    min_depth: float = 0.40
    uniqueness: int = 5
    speckle_window: int = 50
    speckle_range: int = 2
    min_valid_frac: float = 0.5
    dome: float = 0.0           # dome (ambient) light intensity added to the scene; 0 = only the default distant light
    footprint: str = "height"  # height: MuJoCo (object pixels whose stereo point is > thick/2 above the table) | ray: also mask pixels
                               # with no stereo point or one far below the table (pulled to the floor behind the table edge), by
                               # intersecting their camera ray with the top-face plane. Isaac, object over the edge by 20 mm:
                               # height put the centre 9-22 mm short in y (the overhang was lost), rendered depth 0.1 mm
    erode_px: int = 2
    ransac_iters: int = 200
    ransac_thresh: float = 0.003


# ------------------------------------------------------------------------------------------------ scene: textured table top
def texture_table(env, tex=WOOD, repeat=2.0):
    """Visual-only wood top at exactly the table surface (UV mapped; the table cuboid has no UVs) and plain sides; the cuboid
    (collision, physics) is made invisible. Stereo matching needs texture: the plain table gives no disparity."""
    import omni.usd
    from pxr import Gf, Sdf, UsdGeom, UsdShade, Vt
    stage = omni.usd.get_context().get_stage()
    c = env.cfg
    hx, hy, z, th = c.table_size[0] / 2, c.table_size[1] / 2, c.table_z, 0.05
    if stage.GetPrimAtPath("/World/TableVis"):
        return
    top = UsdGeom.Mesh.Define(stage, "/World/TableVis/top")
    top.CreatePointsAttr([(-hx, -hy, z), (hx, -hy, z), (hx, hy, z), (-hx, hy, z)])
    top.CreateFaceVertexCountsAttr([4])
    top.CreateFaceVertexIndicesAttr([0, 1, 2, 3])
    top.CreateNormalsAttr([(0, 0, 1)] * 4)
    top.SetNormalsInterpolation("vertex")
    st = UsdGeom.PrimvarsAPI(top).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex)
    r = repeat
    st.Set(Vt.Vec2fArray([(0, 0), (r * hx / hy, 0), (r * hx / hy, r), (0, r)]))
    mat = UsdShade.Material.Define(stage, "/World/TableVis/wood")
    sh = UsdShade.Shader.Define(stage, "/World/TableVis/wood/pbr")
    sh.CreateIdAttr("UsdPreviewSurface")
    sh.CreateInput("roughness", Sdf.ValueTypeNames.Float).Set(0.6)
    reader = UsdShade.Shader.Define(stage, "/World/TableVis/wood/st")
    reader.CreateIdAttr("UsdPrimvarReader_float2")
    reader.CreateInput("varname", Sdf.ValueTypeNames.Token).Set("st")
    img = UsdShade.Shader.Define(stage, "/World/TableVis/wood/tex")
    img.CreateIdAttr("UsdUVTexture")
    img.CreateInput("file", Sdf.ValueTypeNames.Asset).Set(str(tex))
    img.CreateInput("wrapS", Sdf.ValueTypeNames.Token).Set("repeat")
    img.CreateInput("wrapT", Sdf.ValueTypeNames.Token).Set("repeat")
    img.CreateInput("st", Sdf.ValueTypeNames.Float2).ConnectToSource(reader.ConnectableAPI(), "result")
    sh.CreateInput("diffuseColor", Sdf.ValueTypeNames.Color3f).ConnectToSource(img.ConnectableAPI(), "rgb")
    mat.CreateSurfaceOutput().ConnectToSource(sh.ConnectableAPI(), "surface")
    UsdShade.MaterialBindingAPI.Apply(top.GetPrim()).Bind(mat)
    sides = UsdGeom.Cube.Define(stage, "/World/TableVis/sides")     # body below the top face (2 mm lower: no z-fighting)
    UsdGeom.Xformable(sides).AddTranslateOp().Set(Gf.Vec3d(0, 0, z - 0.002 - (th - 0.002) / 2))
    UsdGeom.Xformable(sides).AddScaleOp().Set(Gf.Vec3f(hx, hy, (th - 0.002) / 2))
    sides.CreateDisplayColorAttr([(0.20, 0.12, 0.08)])
    UsdGeom.Imageable(stage.GetPrimAtPath("/World/Table")).MakeInvisible()


# ------------------------------------------------------------------------------------------------ stereo rig
def look_at_frame(pos, target, up=(0, 0, 1)):
    """Camera axes (columns: right, up, back) for a camera at pos looking at target (USD / MuJoCo: looks along -z)."""
    f = np.asarray(target, float) - np.asarray(pos, float)
    f /= np.linalg.norm(f)
    right = np.cross(f, up)
    right /= np.linalg.norm(right)
    cam_up = np.cross(right, f)
    return np.stack([right, cam_up, -f], axis=1)


class StereoRig:
    def __init__(self, env, s: StereoSetup = StereoSetup()):
        import omni.replicator.core as rep
        import omni.usd
        from pxr import Gf, UsdGeom
        self.env, self.s = env, s
        stage = omni.usd.get_context().get_stage()
        if s.dome > 0 and not stage.GetPrimAtPath("/World/PercDome"):
            from pxr import UsdLux
            UsdLux.DomeLight.Define(stage, "/World/PercDome").CreateIntensityAttr(float(s.dome))
        self.R = R = look_at_frame(s.pos, s.target)
        right = R[:, 0]
        self.f_px = 0.5 * s.height / np.tan(np.deg2rad(s.fovy_deg) / 2)
        focal = 24.0
        v_ap = 2 * focal * np.tan(np.deg2rad(s.fovy_deg) / 2)
        self.cams = {}
        for name, sgn in (("left", -1), ("right", 1)):
            p = np.asarray(s.pos, float) + sgn * s.baseline / 2 * right
            path = f"/World/Stereo/{name}"
            cam = UsdGeom.Camera.Define(stage, path)
            cam.CreateFocalLengthAttr(focal)
            cam.CreateVerticalApertureAttr(float(v_ap))
            cam.CreateHorizontalApertureAttr(float(v_ap * s.width / s.height))
            cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))
            M = Gf.Matrix4d(1.0)
            for i in range(3):                       # USD row vectors: rows = camera axes in world, last row = position
                M.SetRow(i, Gf.Vec4d(*R[:, i], 0.0))
            M.SetRow(3, Gf.Vec4d(*p, 1.0))
            UsdGeom.Xformable(cam).AddTransformOp().Set(M)
            self.cams[name] = (path, p)
        self.rp = {k: rep.create.render_product(v[0], (s.width, s.height)) for k, v in self.cams.items()}
        self.ann = {}
        for k in ("left", "right"):
            a = rep.AnnotatorRegistry.get_annotator("rgb")
            a.attach([self.rp[k]])
            self.ann[k + "_rgb"] = a
        for kind in ("distance_to_image_plane", "instance_id_segmentation"):
            a = rep.AnnotatorRegistry.get_annotator(kind)
            a.attach([self.rp["left"]])
            self.ann[kind] = a

    def capture(self, frames=8):
        """Render without stepping physics; returns left RGB, right RGB, left depth (m, along the optical axis), object mask."""
        # annotator output lags: after the object moved, the segmentation showed the new pose only 2-3 renders later (measured);
        # with 3 frames a measurement right after a push saw a stale image (object 10-20 mm short of its true position)
        for _ in range(frames):
            self.env.world.render()
        L = np.asarray(self.ann["left_rgb"].get_data())[..., :3].copy()
        Rr = np.asarray(self.ann["right_rgb"].get_data())[..., :3].copy()
        depth = np.asarray(self.ann["distance_to_image_plane"].get_data()).astype(np.float64)
        if self.env.SENSORS:                         # rendered depth is not available to the robot (used as a validity mask only)
            depth = np.ones_like(depth)
        seg = self.ann["instance_id_segmentation"].get_data()
        ids, info = np.asarray(seg["data"]), seg["info"]["idToLabels"]
        obj_ids = [int(i) for i, path in info.items() if str(path).startswith("/World/Thin")]
        mask = np.isin(ids, obj_ids)
        return L, Rr, depth, mask


# ------------------------------------------------------------------------------------------------ estimation (thinobj copies)
def sgbm_depth(left_rgb, right_rgb, f, B, s: StereoSetup):
    gl = cv2.cvtColor(left_rgb, cv2.COLOR_RGB2GRAY)
    gr = cv2.cvtColor(right_rgb, cv2.COLOR_RGB2GRAY)
    nd = int(np.ceil((f * B / s.min_depth + 8) / 16.0) * 16)
    mode = cv2.STEREO_SGBM_MODE_HH if s.mode == "hh" else cv2.STEREO_SGBM_MODE_SGBM_3WAY
    sg = cv2.StereoSGBM_create(minDisparity=0, numDisparities=nd, blockSize=s.block, P1=8 * s.block ** 2,
                               P2=32 * s.block ** 2, uniquenessRatio=s.uniqueness, speckleWindowSize=s.speckle_window,
                               speckleRange=s.speckle_range, mode=mode)
    disp = sg.compute(gl, gr).astype(np.float32) / 16.0
    ok = disp > 0.5
    return np.where(ok, f * B / np.maximum(disp, 1e-3), 0.0).astype(np.float64), ok, disp


def backproject(depth, R, p, f, H, W):
    u, v = np.meshgrid(np.arange(W), np.arange(H))
    x = (u - (W - 1) / 2) / f * depth
    y = -(v - (H - 1) / 2) / f * depth
    cam = np.stack([x, y, -depth], -1)
    return cam @ R.T + p


def fit_plane_ransac(pts, iters, thresh, rng):
    best, best_in = None, -1
    N = len(pts)
    for _ in range(iters):
        a, b, c = pts[rng.integers(0, N, 3)]
        n = np.cross(b - a, c - a)
        nn = np.linalg.norm(n)
        if nn < 1e-12:
            continue
        n /= nn
        inl = np.abs(pts @ n - a @ n) < thresh
        k = int(inl.sum())
        if k > best_in:
            best_in, best = k, inl
    P = pts[best]
    ctr = P.mean(0)
    n = np.linalg.svd(P - ctr, full_matrices=False)[2][-1]
    if n[2] < 0:
        n = -n
    return n, -float(n @ ctr)


def perceive(rig: StereoRig, rng, source="sgbm", shape_hint=None) -> ObjectState:
    """source: sgbm (stereo) | depth (rendered depth, no noise: upper bound of the estimation step).
    shape_hint: 'box' | 'disk' forces the footprint model (rigid object: the shape of the first, unoccluded estimate)."""
    env, s = rig.env, rig.s
    L, Rr, depth_gt, mask = rig.capture()
    if mask.sum() < 50:
        raise PerceptionError(f"object mask empty/too small: {int(mask.sum())} px")
    valid = np.isfinite(depth_gt) & (depth_gt > 0)
    if source == "sgbm":
        depth, ok_s, _ = sgbm_depth(L, Rr, rig.f_px, s.baseline, s)
        valid &= ok_s
    else:
        depth = np.where(valid, depth_gt, 0.0)
    P = backproject(depth, rig.R, rig.cams["left"][1], rig.f_px, s.height, s.width)
    if source == "sgbm" and (mask & valid).sum() < s.min_valid_frac * mask.sum():
        raise PerceptionError(f"only {(mask & valid).sum()}/{int(mask.sum())} object pixels are valid")
    table_z = env.cfg.table_z
    grown = ndimage.binary_dilation(mask, iterations=6)
    tbl = (np.abs(P[..., 2] - table_z) < 0.05) & ~grown & valid
    ys, xs = np.nonzero(tbl)
    if len(ys) < 100:
        raise PerceptionError(f"too few table points: {len(ys)}")
    if len(ys) > 4000:
        sel = rng.choice(len(ys), 4000, replace=False)
        ys, xs = ys[sel], xs[sel]
    n, d0 = fit_plane_ransac(P[ys, xs], s.ransac_iters, s.ransac_thresh, rng)
    top = ndimage.binary_erosion(mask, iterations=s.erode_px) & valid
    if top.sum() < 10:
        top = mask & valid
    h = P[top] @ n + d0
    thick = float(np.median(h))
    in_mask = mask & valid
    hm = P[in_mask] @ n + d0
    mp = P[in_mask][hm > 0.5 * thick][:, :2].astype(np.float32)
    if s.footprint == "topray" and source == "sgbm":
        # top-face pixels (stereo height > thick/2), but their xy from the camera ray through the pixel and the top-face plane
        # instead of the SGBM point: block matching smears points at the object border (Isaac, boxes after the push: half sizes
        # +1.3 / +3.9 mm, overhang +2.6 mm, a quarter of the estimates classified as disks)
        cam_p = rig.cams["left"][1]
        sel = np.zeros_like(mask)
        sel[in_mask] = hm > 0.5 * thick
        hall = np.where(valid, P @ n + d0, -np.inf)
        sel |= mask & ((~valid) | (hall < -0.5 * thick - 0.01))       # lost pixels (as "ray")
        dirs = backproject(np.ones((s.height, s.width)), rig.R, cam_p, rig.f_px, s.height, s.width)[sel] - cam_p
        t = (thick - d0 - n @ cam_p) / (dirs @ n)
        mp = (cam_p + t[:, None] * dirs)[:, :2].astype(np.float32)
    if s.footprint == "ray" and source == "sgbm":
        hall = np.where(valid, P @ n + d0, -np.inf)
        lost = mask & ((~valid) | (hall < -0.5 * thick - 0.01))
        if lost.any():
            cam_p = rig.cams["left"][1]
            dirs = backproject(np.ones((s.height, s.width)), rig.R, cam_p, rig.f_px, s.height, s.width)[lost] - cam_p
            t = (thick - d0 - n @ cam_p) / (dirs @ n)
            mp = np.concatenate([mp, (cam_p + t[:, None] * dirs)[:, :2].astype(np.float32)])
    if len(mp) < 10:
        mp = P[in_mask][:, :2].astype(np.float32)
    (mcx, mcy), (mw, mh), mang = cv2.minAreaRect(mp)
    hull_area = float(cv2.contourArea(cv2.convexHull(mp)))
    fill = hull_area / max(mw * mh, 1e-9)
    shape = shape_hint or ("box" if fill > 0.9 else "disk")
    ctr = np.array([mcx, mcy])
    if shape == "disk":
        size, yaw, ctr = (float(np.sqrt(hull_area / np.pi)),), 0.0, mp.mean(0)
    else:
        size = (mw / 2, mh / 2)
        yaw = (float(np.deg2rad(mang)) + np.pi / 2) % np.pi - np.pi / 2
    return ObjectState(pos=np.array([ctr[0], ctr[1], table_z + thick / 2]), yaw=yaw, thickness=thick, size=size,
                       edge_y=env.edge_y, table_z=table_z, shape=shape,
                       extra=dict(mask_px=int(mask.sum()), valid_px=int((mask & valid).sum()), fill=float(fill),
                                  sig_t=float(1.4826 * np.median(np.abs(h - thick)) / np.sqrt(len(h)))))   # = depth.py sigma_thickness

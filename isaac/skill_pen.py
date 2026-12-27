"""Isaac Sim port of skill B (thinobj/skills/axial_extract.py): pull a pen out of a holder along its own axis.

Objects: NVIDIA SimReady (huggingface nvidia/simready-assets, CC-BY-4.0; FlatLab has no pens or holders, user approval 2026-12-13).
  pens: stationery_pen_metal_a01, stationery_pen_plastic_a01, stationery_pen_regular_a01, stationery_pencil_watercolor_azure_a01,
        stationery_marker_large_a01 (real size, 12-20 cm)
  holder: dishware_mug_a01 (8 cm high), a static collider (the MuJoCo holder is fixed as well) with its exact triangle mesh.
The assets' own physics (PhysX variant, rigid bodies, joints of the multi-part pens) is switched off; the pen becomes one rigid body
with convex hulls per mesh and the asset's mass.

Scene (as MuJoCo pen_holder): the pen is dropped into the mug leaning ~15 deg and settles against the rim; raised robot mount (base
z 0.52, MuJoCo HIGH_MOUNT: from the Phase 8 mount the hand does not reach above a pen tip), overhead stereo pair (MuJoCo stereo_top).

Skill (as MuJoCo): approach along the pen axis from above (closing axis horizontal, across the lean plane), go down the axis until the
fingertips are RIM_CLEAR above the rim, close, pull along the axis by the rim height / cos(tilt) + PULL_MARGIN, rise 5 cm, hold.
Success: the pen's lowest point PEN_CLEAR above the rim for the hold time (2 s).
Must be imported after SimulationApp has started.
"""
from __future__ import annotations

import os

import numpy as np

import pen_reach
import skill_c as C
import skills_ab as S
from sr_assets import neutralise as _neutralise, sr_path as _sr_path
from perception import PerceptionError
from skill_c import ObjectState, quat_to_R

PEN_OBJECTS = ("stationery_pen_metal_a01", "stationery_pen_plastic_a01", "stationery_pen_regular_a01",
               "stationery_pencil_watercolor_azure_a01", "stationery_marker_large_a01")
HOLDER_ASSET = "dishware_mug_a01"
HIGH_BASE = (0.0, 0.72, 0.52)       # MuJoCo HIGH_MOUNT (robot_base_z 0.52)
HOLDER_GAP = (0.05, 0.08)           # holder centre this far inside the free edge (m; the mug is 45 mm in radius). 7-10 cm: a pen
                                    # leaning away from the robot put the pre-grasp point (y 0.10, 13-15 cm above the table) out of
                                    # reach (hand stalled at y 0.137)
PEN_TILT0 = 15.0                    # deg, the pen is released at this lean and falls against the rim
PEN_FRICTION = 0.5
SETTLE_S = 1.5
PEN_CLEAR = 0.01                    # success: lowest pen point this far above the rim (m)
TOP_CAM = dict(pos=(0.0, 0.10, 1.35), target=(0.0, 0.21, 0.80))      # MuJoCo stereo_top_pos / stereo_top_target

TIP_REACH = S.TIP_BELOW_TCP         # fingertips beyond the TCP along the approach (Isaac: 9 mm; MuJoCo grip point: 12.5 mm)
RIM_CLEAR = 0.012                   # MuJoCo 5 mm. Isaac: the open fingers spread 40 mm to the sides over the rim; at 5 mm they
                                    # landed on it (opening 37 mm after the close, grasp_lost)
DEPTH_MAX, DEPTH_MIN = 0.035, 0.004 # palm 45 mm above the TCP: at 0.05 the pen's tip hit the palm (100-120 N, e2e_vision/test_v5).
                                    # MuJoCo 0.10: the long pencils lean 55 deg; 8 cm down the axis the fingers pushed the pencil
                                    # over (axis turned 16 deg before the close)
PITCH_MAX = 30.0                    # deg, approach tilt cap (the closing axis stays across the lean plane, so any pitch in that
                                    # plane closes across the pen): along a 54 deg axis leaning away from the robot the hand
                                    # pointing back at the base was not reachable at the full axis tilt nor at 45 deg (stall y 0.14)
PITCHES = (PITCH_MAX,) if os.environ.get("PEN_FIXED_PITCH") else (PITCH_MAX, 15.0, 0.0)    # PEN_FIXED_PITCH=1: old behaviour; deg, tried in this order; the first one the arm can reach is used (pen_reach.py, no simulator state)
REACH_MARGIN = 0.010                # m, the reach check aims this far beyond the target, away from the base. Long pencils leaning 53-56 deg
                                    # away from the robot stopped 7-23 mm short at 30 deg, three identical attempts (e2e v3: 4/50)
EXPOSED_MIN = TIP_REACH + RIM_CLEAR + DEPTH_MIN
TOUCH_N, TOUCH_BACK = 15.0, 0.004   # N, m: contact while going down the pen
W_MAX = 2 * C.FINGER_OPEN
MISS_W = 0.003
PULL_MARGIN = 0.05


class PenEnv(S.SkillEnv):
    GRIP_MIN_W = MISS_W
    def __init__(self, cfg):
        cfg.robot_base = HIGH_BASE
        cfg.finger_stiffness = cfg.finger_stiffness or 2e4          # MuJoCo pen_holder: gripper_kp 20000
        super().__init__(cfg, "pen")
        self.holder = None
        self._geo, self._mass = {}, {}

    # ---- scene
    def _local_points(self, a):
        """Mesh vertices of asset `a` in its root frame (m), cached."""
        if a not in self._geo:
            from pxr import Usd, UsdGeom
            st = Usd.Stage.Open(_sr_path(a))
            pts = []
            for p in st.Traverse(Usd.TraverseInstanceProxies()):        # the SimReady meshes are instance proxies
                if p.IsA(UsdGeom.Mesh):
                    m = UsdGeom.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
                    pts += [tuple(m.Transform(v)) for v in UsdGeom.Mesh(p).GetPointsAttr().Get() or []]
            self._geo[a] = np.array(pts, float) * UsdGeom.GetStageMetersPerUnit(st)
            md = dict(st.GetRootLayer().customLayerData).get("SimReady_Metadata", {})
            self._mass[a] = float(md.get("mass", 0.02))
        return self._geo[a]

    def _holder_geometry(self):
        """Rim circle (centre offset in the mug frame, inner radius) and rim height from the mesh: the top band of vertices."""
        P = self._local_points(HOLDER_ASSET)
        z0, z1 = P[:, 2].min(), P[:, 2].max()
        top = P[P[:, 2] > z1 - 0.003]
        import cv2
        (cx, cy), r_out = cv2.minEnclosingCircle(top[:, :2].astype(np.float32))
        rr = np.hypot(top[:, 0] - cx, top[:, 1] - cy)
        r_in = float(np.percentile(rr, 3))
        # inner floor: lowest vertex inside 0.6 r_in above the outer bottom
        inner = P[np.hypot(P[:, 0] - cx, P[:, 1] - cy) < 0.6 * r_in]
        floor = float(np.percentile(inner[:, 2], 95)) - z0 if len(inner) else 0.005
        return np.array([cx, cy]), r_in, float(r_out), float(z1 - z0), floor, z0

    def reset(self, seed, asset=None):
        import omni.usd
        from isaacsim.core.api.materials import PhysicsMaterial
        from isaacsim.core.experimental.prims import RigidPrim
        from pxr import Gf, PhysxSchema, Usd, UsdGeom, UsdPhysics, UsdShade
        c = self.cfg
        self.rng = rng = np.random.default_rng(seed)
        asset = asset or c.object_pool[int(rng.integers(len(c.object_pool)))]
        stage = omni.usd.get_context().get_stage()
        if self.obj is not None or stage.GetPrimAtPath("/World/Thin").IsValid():
            self.world.stop()
            for p in ("/World/Thin", "/World/Holder"):
                if stage.GetPrimAtPath(p).IsValid():
                    stage.RemovePrim(p)
        # holder (static)
        ctr, r_in, r_out, H, floor, z0 = self._holder_geometry()
        hx = rng.uniform(*c.x_range)
        hy = self.edge_y - rng.uniform(*HOLDER_GAP)
        hyaw = rng.uniform(-np.pi, np.pi)
        Rz = np.array([[np.cos(hyaw), -np.sin(hyaw)], [np.sin(hyaw), np.cos(hyaw)]])
        org = np.array([hx, hy]) - Rz @ ctr                          # mug origin so that the rim centre lands on (hx, hy)
        hold = UsdGeom.Xform.Define(stage, "/World/Holder")
        hold.AddTranslateOp().Set(Gf.Vec3d(float(org[0]), float(org[1]), float(c.table_z - z0 + 0.0005)))
        hold.AddOrientOp().Set(Gf.Quatf(float(np.cos(hyaw / 2)), 0.0, 0.0, float(np.sin(hyaw / 2))))
        hp = stage.DefinePrim("/World/Holder/asset")
        hp.GetReferences().AddReference(_sr_path(HOLDER_ASSET))
        _neutralise(stage, "/World/Holder/asset")
        for p in Usd.PrimRange(hp):
            if p.GetTypeName() == "Mesh":
                UsdPhysics.CollisionAPI.Apply(p)
                UsdPhysics.MeshCollisionAPI.Apply(p).CreateApproximationAttr("none")     # static: exact triangle mesh
                PhysxSchema.PhysxCollisionAPI.Apply(p).CreateContactOffsetAttr(0.002)
        self.holder = dict(center=(float(hx), float(hy)), radius=float(r_in), height=float(H), r_out=r_out, floor=floor)
        # pen
        P = self._local_points(asset)
        lo, hi = P.min(0), P.max(0)
        ext = hi - lo
        ax_i = int(np.argmax(ext))
        L = float(ext[ax_i])
        rad = float(np.median(np.delete(ext, ax_i)) / 2)
        mass = self._mass[asset]
        mu = PEN_FRICTION
        th = np.deg2rad(PEN_TILT0)
        az = rng.uniform(-np.pi, np.pi)
        u = np.array([np.cos(az), np.sin(az)])
        axis = np.array([np.sin(th) * u[0], np.sin(th) * u[1], np.cos(th)])
        base = np.array([hx, hy, c.table_z + floor + 0.003]) - np.array([*u * min(0.6 * (r_in - rad), 0.01), 0.0])
        centre = base + axis * L / 2 + np.array([0, 0, rad * np.sin(th)])
        # orientation: asset long axis (ax_i, centred) -> pen axis
        e = np.zeros(3)
        e[ax_i] = 1.0
        q = _quat_between(e, axis)
        omat = PhysicsMaterial(f"/World/Materials/pen_{seed}", static_friction=mu, dynamic_friction=mu, restitution=0.0)
        self._combine(omat.prim_path)
        body = UsdGeom.Xform.Define(stage, "/World/Thin")
        fit = UsdGeom.Xform.Define(stage, "/World/Thin/fit")
        mid = (lo + hi) / 2
        fit.AddTranslateOp().Set(Gf.Vec3d(*map(float, -mid)))
        ap = stage.DefinePrim("/World/Thin/fit/asset")
        ap.GetReferences().AddReference(_sr_path(asset))
        _neutralise(stage, "/World/Thin/fit/asset")
        body.AddTranslateOp().Set(Gf.Vec3d(*map(float, centre)))
        body.AddOrientOp().Set(Gf.Quatf(float(q[0]), float(q[1]), float(q[2]), float(q[3])))
        UsdPhysics.RigidBodyAPI.Apply(body.GetPrim())
        UsdPhysics.MassAPI.Apply(body.GetPrim()).CreateMassAttr(mass)
        rb = PhysxSchema.PhysxRigidBodyAPI.Apply(body.GetPrim())
        rb.CreateSolverPositionIterationCountAttr(16)
        rb.CreateMaxDepenetrationVelocityAttr(0.5)
        mat = UsdShade.Material(stage.GetPrimAtPath(omat.prim_path))
        n = 0
        for p in Usd.PrimRange(ap):
            if p.GetTypeName() != "Mesh":
                continue
            UsdPhysics.CollisionAPI.Apply(p)
            UsdPhysics.MeshCollisionAPI.Apply(p).CreateApproximationAttr("convexHull")
            api = PhysxSchema.PhysxCollisionAPI.Apply(p)
            api.CreateContactOffsetAttr(0.002)
            api.CreateRestOffsetAttr(0.0)
            UsdShade.MaterialBindingAPI.Apply(p).Bind(mat, UsdShade.Tokens.weakerThanDescendants, "physics")
            n += 1
        assert n > 0, asset
        self.obj = body
        self.pen_local = (P - mid, ax_i, L, rad)
        self.obj_info = dict(asset=asset, shape="pen", thickness=2 * rad, half=(L / 2, rad), mass=mass, friction=mu,
                             x=float(hx), y=float(hy), yaw=float(az), length=L, pen_radius=rad, holder_radius=float(r_in),
                             holder_height=float(H))
        c.shape = "box"
        if c.safety and self.contacts is None:
            from isaacsim.core.prims import RigidPrim as LegacyRigidPrim
            self.contacts = LegacyRigidPrim("/World/Franka/panda_(link[1-7]|hand|leftfinger|rightfinger)", name="robot_contacts",
                                            contact_filter_prim_paths_expr=["/World/Table", "/World/Thin"], max_contact_count=256)
            self.world.scene.add(self.contacts)
        self._finish_reset()
        for _ in range(int(SETTLE_S * c.control_hz)):                # the pen falls against the rim
            self._physics(self.substeps)
        s = self.object_state()
        self.obj_info["tilt_deg"] = float(s.extra["tilt_deg"])
        self.obj_info["h_e"] = float(s.extra["h_e"])
        if S._DBG:
            W, a, pc = self._pen_world()
            print("[dbg] pen", asset, "L %.3f r %.4f" % (L, rad), "holder", {k: np.round(v, 4) for k, v in self.holder.items()},
                  "tilt %.1f h_e %.4f" % (self.obj_info["tilt_deg"], self.obj_info["h_e"]), "pen z min/max %.3f %.3f" % (W[:, 2].min(), W[:, 2].max()),
                  "centre", np.round(pc, 3), flush=True)
        return self

    # ---- observation (ground truth)
    def _pen_world(self):
        p, q = (a.numpy()[0] for a in self.objp.get_world_poses())
        Rm = quat_to_R(q)
        Pl, ax_i, L, rad = self.pen_local
        W = Pl @ Rm.T + p
        a = Rm[:, ax_i]
        return W, (a if a[2] > 0 else -a), p

    def pen_z(self):
        return float(self._pen_world()[2][2])

    def object_state(self) -> ObjectState:
        W, a, p = self._pen_world()
        tip = W[np.argmax(W @ a)]
        hz = self.cfg.table_z + self.holder["height"]
        info = self.obj_info
        return ObjectState(pos=np.array([*self.holder["center"], hz]), yaw=float(np.arctan2(a[1], a[0])),
                           thickness=2 * info["pen_radius"], size=(info["length"] / 2, info["pen_radius"]), edge_y=self.edge_y,
                           table_z=self.cfg.table_z, shape="pen_holder",
                           extra=dict(axis=a, top=tip, holder=dict(self.holder), h_e=float(tip[2] - hz), W=2 * info["pen_radius"],
                                      tilt_deg=float(np.degrees(np.arccos(np.clip(a[2], -1, 1))))))

    def object_height(self):
        """Lowest pen point above the rim, shifted so that env.air counts while it is PEN_CLEAR above the rim (cfg.lift_height)."""
        W, _, _ = self._pen_world()
        return float(W[:, 2].min() - (self.cfg.table_z + self.holder["height"]) - PEN_CLEAR + self.cfg.lift_height)

    # ---- stereo perception
    # The SimReady mug and pens are uniformly coloured: SGBM found few and wrong points on them (rim height 72-117 mm for 80 mm,
    # centre 22-29 mm off, 4/10 scenes "too few pen points"; MuJoCo gave its holder a noise texture for this reason). Measured here
    # from the two segmentation silhouettes instead (left and right camera), with SGBM only for the textured table plane:
    #   rim height: the left outline moved to a plane z = h and re-projected into the right image matches the right outline best at
    #               the true h (1-D search); centre and radius: RANSAC circle on the outline in that plane (the handle and the near
    #               wall below the rim are outliers)
    #   pen axis:   each 2-D centre line + its camera centre spans a plane; the axis is the intersection of the two planes
    def _right_seg(self, rig):
        if "right_seg" not in rig.ann:
            import omni.replicator.core as rep
            a = rep.AnnotatorRegistry.get_annotator("instance_id_segmentation")
            a.attach([rig.rp["right"]])
            rig.ann["right_seg"] = a
            for _ in range(8):
                self.world.render()
        return rig.ann["right_seg"]

    @staticmethod
    def _masks(seg):
        ids, info = np.asarray(seg["data"]), seg["info"]["idToLabels"]
        sel = lambda pre: np.isin(ids, [int(i) for i, pth in info.items() if str(pth).startswith(pre)])
        return sel("/World/Thin"), sel("/World/Holder")

    def perceive(self, rig, rng) -> ObjectState:
        import cv2
        s = rig.s
        rseg = PenEnv._right_seg(self, rig)
        rig.capture()
        penL, holL = PenEnv._masks(rig.ann["instance_id_segmentation"].get_data())
        penR, holR = PenEnv._masks(rseg.get_data())
        if holL.sum() < 200 or holR.sum() < 200:
            raise PerceptionError(f"holder mask too small: {int(holL.sum())} / {int(holR.sum())}")
        if penL.sum() < 40 or penR.sum() < 40:
            raise PerceptionError(f"pen mask too small: {int(penL.sum())} / {int(penR.sum())}")
        f, H, W = rig.f_px, s.height, s.width
        Rc = rig.R
        pL, pR = rig.cams["left"][1], rig.cams["right"][1]
        cx, cy = (W - 1) / 2, (H - 1) / 2

        def ray(uv):
            d = np.stack([(uv[:, 0] - cx) / f, -(uv[:, 1] - cy) / f, -np.ones(len(uv))], 1) @ Rc.T
            return d / np.linalg.norm(d, axis=1, keepdims=True)

        def proj(X, p):
            c = (X - p) @ Rc
            return np.stack([f * c[:, 0] / -c[:, 2] + cx, -f * c[:, 1] / -c[:, 2] + cy], 1)

        # table height: the calibrated value. SGBM found the table plane from this overhead pair only on ~800 points and tilted
        # (normal z 0.03-0.8): the wood grain runs along the image rows and gives no horizontal texture
        tz = self.cfg.table_z
        def outline(m):
            cs, _ = cv2.findContours(m.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
            return max(cs, key=len)[:, 0, :].astype(float)

        cL = outline(holL)
        dL = ray(cL)

        def on_plane(z):
            t = (z - pL[2]) / dL[:, 2]
            return pL + t[:, None] * dL

        def rim_fit(z, iters=120):
            X = on_plane(z)[:, :2]
            best = None
            for _ in range(iters):
                a, b, c_ = X[rng.choice(len(X), 3, replace=False)]
                cc = _circle3(a, b, c_)
                if cc is None or not (0.01 < cc[1] < 0.12):
                    continue
                inl = np.abs(np.hypot(*(X - cc[0]).T) - cc[1]) < 0.002
                if best is None or inl.sum() > best[1].sum():
                    best = (cc, inl)
            return X, best

        # rim height: silhouette side edges. The cameras are parallel (rows are epipolar lines), so the leftmost (rightmost) holder
        # pixel of a row in the two images is the same rim / wall point where the edge is steep; its disparity gives its depth. The
        # rim is the top of these points. (Transferring the whole outline, or only its rim arc, between the views was ambiguous:
        # the near-horizontal arcs slide along themselves under the horizontal disparity; rim heights 34-200 mm for 80 mm.)
        hts = []
        rowsR = set(np.nonzero(holR.any(1))[0].tolist())
        ext = {}
        for v in np.nonzero(holL.any(1))[0]:
            if v in rowsR:
                uL, uR = np.nonzero(holL[v])[0], np.nonzero(holR[v])[0]
                ext[v] = (uL.min(), uL.max(), uR.min(), uR.max())
        for side in (0, 1):
            for v, e4 in ext.items():
                if (v - 2) not in ext or (v + 2) not in ext:
                    continue
                if abs(ext[v - 2][side] - ext[v + 2][side]) > 4 or abs(ext[v - 2][2 + side] - ext[v + 2][2 + side]) > 4:
                    continue                                   # not steep: the row extremes are not the same point
                uLx, uRx = (e4[0] - 2, e4[2] - 2) if side == 0 else (e4[1] + 2, e4[3] + 2)
                near_pen = lambda m, u: bool(m[max(v - 2, 0):v + 3, max(u - 2, 0):u + 3].any())
                if near_pen(penL, uLx) or near_pen(penR, uRx):
                    continue                                   # the pen crosses the outline here: the extreme is an occlusion edge
                disp = float(e4[side] - e4[2 + side])
                if disp < 5:
                    continue
                dep = f * s.baseline / disp
                X3 = pL + dep * (np.array([(e4[side] - cx) / f, -(v - cy) / f, -1.0]) @ Rc.T)
                hts.append(X3[2] - tz)
        hts = np.sort(np.array(hts))
        if len(hts) < 10:
            raise PerceptionError("too few holder edge points")
        # the highest 6 mm band that holds a fair share of the points (a few wrong mask pixels made the rim 126-226 mm high)
        n_in = np.array([((hts <= h) & (hts > h - 0.006)).sum() for h in hts])
        h_top = hts[np.nonzero(n_in >= max(0.5 * n_in.max(), 5))[0][-1]] if n_in.max() >= 5 else hts[-1]
        top = hts[(hts <= h_top) & (hts > h_top - 0.006)]
        z_rim = tz + float(np.median(top))
        X, best = rim_fit(z_rim, 300)
        if best is None or best[1].sum() < 0.2 * len(X):
            raise PerceptionError("no rim circle")
        (hx, hy), Rh = _circle_lsq(X[best[1]])
        holder = dict(center=(float(hx), float(hy)), radius=float(Rh), height=float(z_rim - tz))

        # pen axis: plane through each camera centre and its 2-D centre line
        def line2d(m):
            vv, uu = np.nonzero(m)
            Q = np.stack([uu, vv], 1).astype(float)
            c0 = Q.mean(0)
            e = np.linalg.svd(Q - c0, full_matrices=False)[2][0]
            sp = (Q - c0) @ e
            return c0, e, sp, Q

        planes = []
        for m, p in ((penL, pL), (penR, pR)):
            c0, e, sp, _ = line2d(m)
            r1, r2 = ray(np.array([c0 - 50 * e, c0 + 50 * e]))
            nn = np.cross(r1, r2)
            planes.append((nn / np.linalg.norm(nn), p))
        (n1, p1), (n2, p2) = planes
        d = np.cross(n1, n2)
        self._axis_src = "planes"
        if np.linalg.norm(d) > 0.1:
            d = d / np.linalg.norm(d)
            A = np.stack([n1, n2, d])
            x0 = np.linalg.solve(A, np.array([n1 @ p1, n2 @ p2, d @ ((p1 + p2) / 2)]))
        else:
            # the pen runs along the image rows (lean azimuth along the baseline): the two planes nearly coincide (|n1 x n2| < 0.1;
            # below 0.05 the axis was off by up to 90 deg; 0.2 also took well-conditioned scenes, where this is worse: 5-11 deg). Then: tip depth from the disparity of the outer silhouette end, and the axis through the rim
            # point the pen rests on (left plane x rim circle, the intersection nearer the tip)
            self._axis_src = "rim"
            c0, e0, sp, _ = line2d(penL)
            hc = proj(np.array([[hx, hy, z_rim]]), pL)[0]
            sg = 1.0 if (c0 - hc) @ e0 > 0 else -1.0             # towards the outer (tip) end
            endL = c0 + e0 * sg * np.percentile(sg * sp, 99.5)
            c0r, er0, spr, _ = line2d(penR)
            sgr = 1.0 if er0 @ (sg * e0) > 0 else -1.0
            endR = c0r + er0 * sgr * np.percentile(sgr * spr, 99.5)
            disp = float(endL[0] - endR[0])
            if disp < 5:
                raise PerceptionError("pen tip disparity")
            dep = f * s.baseline / disp
            qq = (line2d(penL)[3] - c0) @ np.array([-e0[1], e0[0]])
            w_px0 = float(np.percentile(qq, 95) - np.percentile(qq, 5))
            tip0 = pL + dep * (np.array([(endL[0] - cx) / f, -(endL[1] - cy) / f, -1.0]) @ Rc.T)
            r_rest = Rh - 0.004                                  # inner rim edge (the outline gives the outer one; wall ~4 mm)
            z_rest = z_rim + 0.5 * w_px0 * dep / f               # the axis passes one pen radius above the edge
            A_ = n1[0] * r_rest
            B_ = n1[1] * r_rest
            C_ = n1 @ pL - n1[0] * hx - n1[1] * hy - n1[2] * z_rest
            rr = np.hypot(A_, B_)
            if rr < 1e-9 or abs(C_) > rr:
                raise PerceptionError("pen plane misses the rim")
            ph = np.arctan2(B_, A_)
            cands = [np.array([hx + r_rest * np.cos(ph + k * np.arccos(C_ / rr)), hy + r_rest * np.sin(ph + k * np.arccos(C_ / rr)),
                               z_rest]) for k in (1, -1)]
            rest = min(cands, key=lambda q: np.linalg.norm(q - tip0))
            d = tip0 - rest
            d = d / np.linalg.norm(d)
            x0 = rest
        d = d if d[2] > 0 else -d
        # tip: the left silhouette end along the line, back-projected onto the 3-D axis. The silhouette end is the rim of the pen's
        # end face, which overhangs the axis end in the image by r |d.v| f / depth (v: viewing ray); uncorrected, the 18.6 mm marker
        # leaning towards the camera read 10-25 mm too long along its axis
        c0, e, sp, Q = line2d(penL)
        q_ = (Q - c0) @ np.array([-e[1], e[0]])
        w_px = float(np.percentile(q_, 95) - np.percentile(q_, 5))

        def axis_point(uv):
            r = ray(uv[None])[0]
            w0 = x0 - pL
            b_, d_, e_ = d @ r, d @ w0, r @ w0
            return x0 + d * (b_ * e_ - d_) / max(1 - b_ * b_, 1e-9)

        ends = [c0 + e * np.percentile(sp, 99.5), c0 + e * np.percentile(sp, 0.5)]
        k_top = int(np.argmax([axis_point(u)[2] for u in ends]))
        end, sgn = ends[k_top], (1.0 if k_top == 0 else -1.0)
        tip = axis_point(end)
        for _ in range(2):
            vdir = (tip - pL) / np.linalg.norm(tip - pL)
            depth_tip = float(-((tip - pL) @ Rc)[2])
            r_px = 0.5 * w_px                                    # the silhouette width is the diameter in px at this depth
            tip = axis_point(end - sgn * e * r_px * abs(float(d @ vdir)))
        tip, d = PenEnv._refine(tip, d, w_px, (penL, penR), (pL, pR), (hx, hy, z_rim, Rh), line2d, proj, Rc, f, tz)
        depth_tip = float(-((tip - pL) @ Rc)[2])
        diam = float(np.clip(w_px * depth_tip / f, 0.002, 0.03))
        hz = z_rim
        if S._DBG:
            print("[dbg] pen perc rim z %.4f (%d edge pts) r %.4f inl %d/%d tip %s axis %s diam %.4f" %
                  (z_rim - tz, len(hts), Rh, best[1].sum(), len(X), np.round(tip, 3), np.round(d, 3), diam), flush=True)
        return ObjectState(pos=np.array([hx, hy, hz]), yaw=float(np.arctan2(d[1], d[0])), thickness=diam,
                           size=(0.0, diam / 2), edge_y=self.edge_y, table_z=tz, shape="pen_holder",
                           extra=dict(axis=d, top=tip, holder=holder, h_e=float(tip[2] - hz), W=diam,
                                      tilt_deg=float(np.degrees(np.arccos(np.clip(d[2], -1, 1))))))

    @staticmethod
    def _refine(tip, d, w_px, masks, cams, mug, line2d, proj, Rc, f, tz):
        """Least squares on the axis ends T (top) and B (bottom): both ends of the silhouette in both images, with what holds for a pen
        leaning in a mug: it touches the rim and its lower end stands on the floor. With the two images alone the axis is ill-conditioned
        when the pen lies along the image rows (thick marker: tip 10-20 mm too low, also with the simulator's masks)."""
        from scipy.optimize import least_squares
        hx, hy, z_rim, Rh = mug
        zf = tz + 0.004                                          # inner floor of the mug
        r = 0.5 * w_px * float(-((tip - cams[0]) @ Rc)[2]) / f
        obs = []
        for m, p in zip(masks, cams):
            c0, e, sp, _ = line2d(m)
            a, b = proj(np.stack([tip, tip - 0.05 * d]), p)
            e = e if e @ (a - b) > 0 else -e
            sp = (line2d(m)[3] - c0) @ e
            obs.append((p, e, np.array([-e[1], e[0]]), c0 + e * np.percentile(sp, 99.5), c0 + e * np.percentile(sp, 0.5)))

        def res(x):
            T, B = x[:3], x[3:]
            a = (T - B) / max(np.linalg.norm(T - B), 1e-6)
            out = []
            for p, e, n, uT, uB in obs:
                P = proj(np.stack([T, B]), p)
                for q, X, u, s in ((P[0], T, uT, 1.0), (P[1], B, uB, -1.0)):
                    v = X - p
                    over = s * r * abs(float(a @ v)) / np.linalg.norm(v) * f / float(-(v @ Rc)[2])      # the end face overhangs the axis end
                    out += [float((q + over * e - u) @ e) / (1.0 if s > 0 else 3.0), float((q - u) @ n) / 0.3]    # lower end: may be hidden by the wall
            t = (z_rim - B[2]) / max(a[2], 0.1)
            for _ in range(2):
                c = B + t * a                                    # axis point nearest to the rim: one radius inside / above it
                g = np.array([np.hypot(c[0] - hx, c[1] - hy) - (Rh - 0.004), c[2] - z_rim])
                h = np.array([np.array([a[0], a[1]]) @ (c[:2] - [hx, hy]) / max(np.hypot(c[0] - hx, c[1] - hy), 1e-6), a[2]])
                t -= float(g @ h) / max(float(h @ h), 1e-6)
            c = B + t * a
            out.append((np.hypot(np.hypot(c[0] - hx, c[1] - hy) - (Rh - 0.004), c[2] - z_rim) - r) / 0.01)
            out.append((B[2] - zf - r * np.sqrt(max(1 - a[2] ** 2, 0.0))) / 0.02)
            return np.array(out)
        B0 = tip - d * (tip[2] - zf) / max(d[2], 0.2)
        # the start decides which side of the rim it finds: also from the tip's own disparity
        best = None
        starts = [np.concatenate([tip, B0])]
        for zt in (0.03, 0.06):
            v = (tip - cams[0]) / np.linalg.norm(tip - cams[0])
            T = cams[0] + v * (z_rim + zt - cams[0][2]) / v[2]
            starts.append(np.concatenate([T, [hx - 0.5 * (T[0] - hx), hy - 0.5 * (T[1] - hy), zf]]))
        for x0 in starts:
            o = least_squares(res, x0, loss="soft_l1", x_scale=0.01)
            if best is None or o.cost < best.cost:
                best = o
        T, B = best.x[:3], best.x[3:]
        a = (T - B) / np.linalg.norm(T - B)
        if a[2] < 0.1:
            return tip, d
        return T, a


def _circle3(a, b, c):
    A = np.array([[b[0] - a[0], b[1] - a[1]], [c[0] - a[0], c[1] - a[1]]]) * 2
    if abs(np.linalg.det(A)) < 1e-12:
        return None
    rhs = np.array([b @ b - a @ a, c @ c - a @ a])
    o = np.linalg.solve(A, rhs)
    return o, float(np.linalg.norm(a - o))


def _circle_lsq(X):
    A = np.column_stack([2 * X, np.ones(len(X))])
    sol = np.linalg.lstsq(A, (X ** 2).sum(1), rcond=None)[0]
    o = sol[:2]
    return o, float(np.sqrt(sol[2] + o @ o))


def _quat_between(a, b):
    a, b = np.asarray(a, float) / np.linalg.norm(a), np.asarray(b, float) / np.linalg.norm(b)
    v, w = np.cross(a, b), 1.0 + float(a @ b)
    if w < 1e-9:
        v = np.cross(a, [1.0, 0, 0]) if abs(a[0]) < 0.9 else np.cross(a, [0, 1.0, 0])
        w = 0.0
    q = np.array([w, *v])
    return q / np.linalg.norm(q)


# ------------------------------------------------------------------------------------------------ skill B phases
def exposed_along_axis(s):
    a = np.asarray(s.extra["axis"], float)
    return float(s.extra["h_e"] / max(abs(a[2]) / np.linalg.norm(a), 1e-3))


def applicable(s):
    m = {"exposed": s.extra["h_e"] - (TIP_REACH + RIM_CLEAR + DEPTH_MIN * float(np.asarray(s.extra["axis"])[2])), "width": (W_MAX - 0.005) - s.extra["W"]}
    return [k for k, v in m.items() if v < 0]


def _frame(s, R_ref, pitch_max=PITCH_MAX):
    a = np.asarray(s.extra["axis"], float)
    a = a / np.linalg.norm(a)
    c = np.cross(a, [0.0, 0.0, 1.0])
    if np.linalg.norm(c) < 1e-6:
        c = np.array([1.0, 0.0, 0.0])
    c = c / np.linalg.norm(c)
    tilt = np.arccos(np.clip(a[2], -1, 1))
    pm = np.deg2rad(pitch_max)
    if tilt > pm:                                # rotate the approach about the closing axis towards vertical (stays in the lean plane)
        h = a - np.array([0, 0, a[2]])
        h = h / max(np.linalg.norm(h), 1e-9)
        a_app = np.cos(pm) * np.array([0, 0, 1.0]) + np.sin(pm) * h
    else:
        a_app = a
    z = -a_app
    best = None
    for cc in (c, -c):
        R = np.stack([np.cross(cc, z), cc, z], axis=1)
        ang = float(np.arccos(np.clip((np.trace(R_ref.T @ R) - 1) / 2, -1, 1)))
        if best is None or ang < best[0]:
            best = (ang, R)
    return a, best[1]


def _reachable_frame(ctx, s, tip):
    """Pen axis and hand frame at the steepest pitch of PITCHES whose approach the arm reaches by its kinematics."""
    q = ctx.env.joints()[:7].astype(float)
    for pm in PITCHES:
        a, R = _frame(s, C.R_DOWN, pm)
        pre = tip + a * (TIP_REACH + 0.01)
        r = pen_reach.approach(pre, tip - a * DEPTH_MIN, R, q, far=REACH_MARGIN)
        if r["ok"]:
            return a, R, pm
    return (*_frame(s, C.R_DOWN), PITCH_MAX)


def approach_axis(ctx):
    s = ctx.feat
    tip = np.asarray(s.extra["top"], float)
    a, R, ctx.info["pitch_max"] = _reachable_frame(ctx, s, tip)
    ctx.R_grasp, ctx.pen_axis = R, a
    # fingertips (TIP_REACH beyond the TCP along the hand z) stay RIM_CLEAR above the rim, in height: the hand may be pitched less
    # than the pen (PITCH_MAX)
    cos_p = float(-R[:, 2] @ np.array([0, 0, 1.0]))
    depth = float(np.clip((s.extra["h_e"] - TIP_REACH * cos_p - RIM_CLEAR) / max(a[2], 0.3), DEPTH_MIN, DEPTH_MAX))
    ctx.info["grip_depth"] = depth
    ctx.axis_grip = tip - a * depth + ctx.offset
    pre = tip + a * (TIP_REACH + 0.01)
    cur = ctx.env.tcp()[0]
    high = pre[2]
    ok = yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], high)]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from C.move(ctx, np.array([pre[0], pre[1], high]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, np.array([pre[0], pre[1], high]), R, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, pre, R, -1.0, tol=0.006, max_steps=200))
    if S._DBG:
        print("[dbg] pen approach ok", ok, "tcp", np.round(ctx.env.tcp()[0], 3), "pre", np.round(pre, 3), flush=True)
    if not ok:
        ctx.info["fail_reason"] = "approach_unreachable"
    return ok


def descend_axis(ctx):
    env, g, ok = ctx.env, C.move(ctx, ctx.axis_grip, ctx.R_grasp, -1.0, speed=0.3, tol=0.004, max_steps=200), False
    while True:
        try:
            next(g)
        except StopIteration as e:
            ok = e.value
            break
        yield
        if env.f_ext > TOUCH_N:                         # the palm or a finger is on the pen or the mug: back off a little, close there
            ctx.info["descend_touch"] = env.f_ext
            up = env.tcp()[0] + ctx.pen_axis * TOUCH_BACK
            yield from C.move(ctx, up, ctx.R_grasp, -1.0, speed=0.3, tol=0.002, max_steps=30)
            break
    ctx.info["descend_ok"] = bool(ok)
    return True


def close_axis(ctx):
    pos = ctx.env.tcp()[0].copy()
    if S._DBG:
        W_, a_, _ = ctx.env._pen_world()
        tcp, Rh, _ = ctx.env.tcp()
        tip_t = W_[np.argmax(W_ @ a_)]
        rel = tcp - tip_t
        off = rel - a_ * (rel @ a_)                          # TCP offset from the true axis, perpendicular to it
        print("[dbg] close: tcp-grip %s | off true axis %.1f mm (along closing %.1f, along hand x %.1f) | depth below true tip %.1f mm"
              " | hand z vs axis %.1f deg" % (np.round(1000 * (tcp - ctx.axis_grip), 1), 1000 * np.linalg.norm(off),
              1000 * off @ Rh[:, 1], 1000 * off @ Rh[:, 0], -1000 * rel @ a_,
              np.degrees(np.arccos(np.clip(-Rh[:, 2] @ a_, -1, 1)))), flush=True)
    for _ in range(30):
        ctx.env.step(pos, ctx.R_grasp, 1.0)
        yield
    w = ctx.env.gripper_width()
    ctx.info["grip_width"] = w
    if w <= MISS_W:
        ctx.info["fail_reason"] = "miss"
        return False
    return True


def extract(ctx):
    s, a = ctx.feat, ctx.pen_axis
    H = s.extra["holder"]["height"]
    pull = H / max(a[2], 0.3) + PULL_MARGIN
    env = ctx.env
    cur = env.tcp()[0].copy()
    z0 = env.pen_z()
    ok = yield from C.move(ctx, cur + a * pull, ctx.R_grasp, 1.0, speed=0.25, tol=0.01, max_steps=300)
    ctx.info["pull_reached"] = bool(ok)
    # the arm can run out of reach along a pen leaning away (stalled after 18 mm without any force, reported as "jammed"): the height still
    # missing is lifted straight up
    now = env.tcp()[0].copy()
    yield from C.move(ctx, np.array([now[0], now[1], cur[2] + a[2] * pull + 0.05]), ctx.R_grasp, 1.0, speed=0.3, tol=0.01, max_steps=200, trim=True)
    ctx.info["pull_rise"] = float(env.pen_z() - z0)
    # sensors: the hand has risen and still holds something, so the pen came along; else the true rise decides
    failed = (env.tcp()[0][2] - cur[2] < 0.02 or env.gripper_width() <= MISS_W) if env.SENSORS else ctx.info["pull_rise"] < 0.02
    if failed:
        ctx.info["fail_reason"] = "jammed" if env.gripper_width() > MISS_W else "slipped"
        return False
    return True


S.SKILLS["axial_extract"] = [("approach", approach_axis), ("descend", descend_axis), ("close", close_axis), ("lift", extract),
                             ("hold", S.hold)]
S.APPLICABLE["pen_holder"] = ("axial_extract", applicable)

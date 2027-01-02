"""Isaac Sim ports of the Phase 9 skills beyond the edge slide (docs/faz9_notlar.md): A = direct pinch (thinobj/skills/direct_pinch.py)
and rim lift (thinobj/skills/rim_lift.py), with the 9.6 closed loop (thinobj/skills/closed_loop.py: re-measure, re-check, restart).

Objects are FlatLab assets only (user constraint): A on thick or short flat objects (Book, Box, Disk_Case, Board, Clock), rim lift on
FlatLab plates. Skill B (pen in a holder) has no FlatLab object (no pen, no holder) and D is out of scope (docs/faz9_notlar.md 9.5).
Must be imported after SimulationApp has started.
"""
from __future__ import annotations

import numpy as np
from scipy import ndimage

import skill_c as C
from perception import PerceptionError, backproject, fit_plane_ransac, perceive, sgbm_depth
from skill_c import FINGER_OPEN, R_DOWN, R_MID, R_PINCH, ObjectState, ThinEdgeEnv, quat_to_R, rotz

# ------------------------------------------------------------------------------------------------ scenes
PINCH_OBJECTS = ("Book/Book5", "Box/Box1", "Disk_Case/Disk_Case1", "Board/Board2", "Disk/Disk1")   # Clock3: recessed face (median top 3 mm under the rim): h_e below h_min
PLATE_OBJECTS = ("Plate/Plate1", "Plate/Plate2", "Plate/Plate3", "Plate/Plate5", "Plate/Plate6")
# SimReady plates with a foot ring: the underside is 11-31 mm above the table 4-12 mm inside the edge (FlatLab: a 25-38 deg wedge)
SR_PLATE_OBJECTS = ("SR/dishware_plate_a01", "SR/dishware_plate_a03", "SR/dishware_plate_medium_b01", "SR/dishware_plate_small_b01",
                    "SR/dishware_teaset_plate_ceramic_old_a01")
ROUND = ("Disk", "Clock")              # categories modelled as a disk footprint              # categories modelled as a disk footprint

# scene parameters (MuJoCo values where they exist)
PINCH_CIRCUMRADIUS = 0.045             # flat objects: short side <= 70 mm at the largest scale (A's width limit w_max - 5 mm = 75 mm)
PINCH_DISK_RADIUS = 0.030              # as the Phase 8 disks (diameter 51-69 mm)
PLATE_DIAMETER = (0.17, 0.23)          # thinobj/env/objects.py plate_object: R = 10 cm x scale (17-23 cm)
PLATE_LIP = (0.022, 0.028)             # lip top above the table; the FlatLab plates are flatter (h/D 0.014-0.06): z is scaled to this
PLATE_EDGE_GAP = (0.003, 0.012)        # near lip inside the table edge (plate_edge_gap)
PLATE_MASS = (0.10, 0.25)
PUSH_EDGE_GAP = (0.010, 0.050)         # push_rim scene: near lip this far inside the table edge (a push is always needed)
RIM_SLOPE_DEFAULT = 25.0               # deg, when the stereo rim profile is not a clean slope (textureless plates)


class SkillEnv(ThinEdgeEnv):
    """ThinEdgeEnv with the A (pinch) and rim-lift (plate) scenes. reset(seed, asset) places one FlatLab object."""

    def __init__(self, cfg, scene="pinch"):
        self.scene = scene
        if scene in ("plate", "plate_push"):
            cfg.finger_stiffness = cfg.finger_stiffness or 2e4    # MuJoCo plate scene: gripper_kp 20000 (asset 400 N/m: ~0.6 N on a 3 mm lip)
        if scene == "plate_push" and cfg.grip_force == 20.0:
            # Franka Hand continuous force (70 N). At 20 N the plates held by the rim slipped out in the lift: first try 10/50, the
            # successes 0.14-0.22 kg, the slips 0.17-0.25 kg (results/isaac/skills/v0_push_rim_20N). 70 N: 9/10 on 990000-1 (0/10)
            cfg.grip_force = 70.0
        super().__init__(cfg)
        self._profiles = {}

    def reset(self, seed, asset=None):
        c = self.cfg
        if self.scene == "flat":                       # the C scene (ThinEdgeEnv placement: 3-9 cm from the free edge), isaac/e2e.py
            if asset:
                c.object_pool = (asset,)
            return ThinEdgeEnv.reset(self, seed)
        self.rng = rng = np.random.default_rng(seed)
        asset = asset or c.object_pool[int(rng.integers(len(c.object_pool)))]
        cat = asset.split("/")[0]
        mu = rng.uniform(*c.friction_range)
        x = rng.uniform(*c.x_range)
        yaw = rng.uniform(-np.pi, np.pi)
        approx = "convexHull"
        if self.scene in ("plate", "plate_push"):
            D = rng.uniform(*PLATE_DIAMETER)
            H = rng.uniform(*PLATE_LIP)
            if asset.startswith("SR/"):                 # SimReady plate: real size (its foot ring and lip are the point), not rescaled
                from sr_assets import mesh_points
                Pm = mesh_points(asset[3:])
                ext = Pm.max(0) - Pm.min(0)
                D, H = float(max(ext[0], ext[1])), float(ext[2])
            gap = rng.uniform(*(PLATE_EDGE_GAP if self.scene == "plate" else PUSH_EDGE_GAP))
            mass = rng.uniform(*PLATE_MASS)
            shape, half, t = "plate", (D / 2,), H
            dims = (D, D, H)
            y = self.edge_y - gap - D / 2
            approx = "convexDecomposition"
            extra = dict(lip_to_edge=float(gap))
        else:
            k = rng.uniform(*c.size_scale_range)
            t = c.thickness_mm * 1e-3
            mass = rng.uniform(*c.mass_range)
            if cat in ROUND:
                shape, r = "disk", PINCH_DISK_RADIUS * k
                half, dims, rad = (float(r),), (2 * r, 2 * r, t), r
            else:
                shape = "box"
                aspect = self._asset_xy(asset)
                hx, hy = np.asarray(aspect) / np.hypot(*aspect) * PINCH_CIRCUMRADIUS * k
                half, dims, rad = (float(hx), float(hy)), (2 * hx, 2 * hy, t), float(np.hypot(hx, hy))
            d = rng.uniform(rad + 0.01, rad + 0.06)                 # whole object on the table, near the free edge (reach)
            y = self.edge_y - d
            extra = {}
        c.shape = shape if shape != "plate" else "disk"
        self.obj_info = dict(asset=asset, shape=shape, thickness=float(t), half=half, mass=float(mass), friction=float(mu),
                             x=float(x), y=float(y), yaw=float(yaw), **extra)
        if self.obj is not None:
            self.world.stop()
            import omni.usd
            omni.usd.get_context().get_stage().RemovePrim("/World/Thin")
        from isaacsim.core.api.materials import PhysicsMaterial
        omat = PhysicsMaterial(f"/World/Materials/obj_{seed}", static_friction=mu, dynamic_friction=mu, restitution=0.0)
        self._combine(omat.prim_path)
        pose = dict(position=np.array([x, y, c.table_z + t / 2 + 0.0005]), orientation=np.array([np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]),
                    mass=mass)
        self.obj = self._add_flatlab(asset, pose, *dims, omat, approx=approx)
        if c.safety and self.contacts is None:
            from isaacsim.core.prims import RigidPrim as LegacyRigidPrim
            self.contacts = LegacyRigidPrim("/World/Franka/panda_(link[1-7]|hand|leftfinger|rightfinger)", name="robot_contacts",
                                            contact_filter_prim_paths_expr=["/World/Table", "/World/Thin"], max_contact_count=256)
            self.world.scene.add(self.contacts)
        self._finish_reset()
        if shape == "plate":
            self.obj_info.update(self._plate_profile(asset, dims))
        return self

    def _finish_reset(self):
        """The tail of ThinEdgeEnv.reset (robot, gains, counters, settling)."""
        from isaacsim.core.experimental.prims import Articulation, RigidPrim
        c = self.cfg
        self.world.reset()
        self.robot = Articulation("/World/Franka")
        self.hand = RigidPrim("/World/Franka/panda_hand")
        self.objp = RigidPrim("/World/Thin")
        n = self.robot.num_dofs
        mx = self.robot.get_dof_max_efforts().numpy().copy()
        mx[0, 7:] = c.grip_force
        self.robot.set_dof_max_efforts(mx)
        self._grip_eff = c.grip_force
        if c.finger_stiffness > 0:
            kp, kd = (g.numpy().copy() for g in self.robot.get_dof_gains())
            kp[0, 7:] = c.finger_stiffness
            kd[0, 7:] = 2 * np.sqrt(c.finger_stiffness * 0.02)
            self.robot.set_dof_gains(kp, kd)
        q = np.zeros((1, n))
        q[0, :7] = c.home_q
        q[0, 7:] = FINGER_OPEN
        self.robot.set_dof_positions(q)
        self.robot.set_dof_position_targets(q)
        self.q_cmd = q[0].copy()
        self.hand_index = self.robot.link_names.index("panda_hand")
        self.open_target = FINGER_OPEN
        self.air = 0
        self.steps = 0
        self.safety_reason, self.f_table_peak, self.f_other_peak = "", 0.0, 0.0
        self.grip_air, self._grip_z, self.f_ext_peak, self.f_ext = 0, None, 0.0, 0.0
        self._viol, self.f_spikes = 0, 0
        self.hold_needed = int(round(c.hold_time_s * c.control_hz))
        for _ in range(30):
            self._physics(self.substeps)

    def _plate_profile(self, asset, dims):
        """Oracle rim features from the scaled mesh: rim slope (outer band 0.7-0.95 R) and the lip top height."""
        if asset not in self._profiles:
            from pxr import Usd, UsdGeom
            st = Usd.Stage.Open(self._asset_path(asset))
            pts = []
            for p in st.Traverse(Usd.TraverseInstanceProxies()):
                if p.IsA(UsdGeom.Mesh):
                    m = UsdGeom.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
                    pts += [tuple(m.Transform(v)) for v in UsdGeom.Mesh(p).GetPointsAttr().Get() or []]
            P = np.array(pts)
            lo, hi = P.min(0), P.max(0)
            self._profiles[asset] = ((P - lo) / np.maximum(hi - lo, 1e-9))         # unit box
        U = self._profiles[asset]
        D, _, H = dims
        r = np.hypot(U[:, 0] - 0.5, U[:, 1] - 0.5) * D        # m (unit box -> diameter D)
        z = U[:, 2] * H
        R = D / 2
        rc, zm = [], []                                        # top surface per 2 mm ring (as perceive_plate)
        for lo_ in np.arange(0.5 * R, R, 0.002):
            sel = (r >= lo_) & (r < lo_ + 0.002)
            if sel.any():
                rc.append(lo_ + 0.001)
                zm.append(z[sel].max())
        rc, zm = np.array(rc), np.array(zm)
        band = (rc > 0.7 * R) & (rc < 0.95 * R)
        slope = np.polyfit(rc[band], zm[band], 1)[0] if band.sum() >= 3 else np.tan(np.deg2rad(20))
        return dict(rim_slope=float(np.arctan(max(slope, 0.0))), lip_h=float(z[r > 0.9 * R].max()))

    # ---- observation
    def object_state(self) -> ObjectState:
        p, q = (a.numpy()[0] for a in self.objp.get_world_poses())
        Rm = quat_to_R(q)
        info = self.obj_info
        extra = {}
        if info["shape"] == "plate":
            extra = dict(plate_radius=info["half"][0], rim_slope=info["rim_slope"], h_e=info["lip_h"])
        return ObjectState(pos=p.astype(float), yaw=float(np.arctan2(Rm[1, 0], Rm[0, 0])), thickness=info["thickness"],
                           size=info["half"], edge_y=self.edge_y, table_z=self.cfg.table_z, shape=info["shape"], extra=extra)

    def object_height(self):
        """Lowest point of the object above the table (oriented box / cylinder), as MuJoCo's body_bottom_z."""
        p, q = (a.numpy()[0] for a in self.objp.get_world_poses())
        Rm = quat_to_R(q)
        info = self.obj_info
        h = info["thickness"] / 2 * abs(Rm[2, 2])
        if info["shape"] in ("disk", "plate"):
            h += info["half"][0] * np.sqrt(max(0.0, 1 - Rm[2, 2] ** 2))
        else:
            h += info["half"][0] * abs(Rm[2, 0]) + info["half"][1] * abs(Rm[2, 1])
        return float(p[2] - h - self.cfg.table_z)

    def object_force_y(self):
        """|Robot-object contact force along world y| (N): the push direction."""
        m = self.contacts.get_contact_force_matrix(dt=1.0 / self.cfg.physics_hz)
        return 0.0 if m is None else float(abs(np.asarray(m)[:, 1, 1].sum()))

    def object_force(self):
        """Robot-object contact force magnitude (N)."""
        m = self.contacts.get_contact_force_matrix(dt=1.0 / self.cfg.physics_hz)
        if m is None:
            return 0.0
        return float(np.linalg.norm(np.asarray(m)[:, 1], axis=-1).sum())


# ------------------------------------------------------------------------------------------------ perception of a plate (SGBM)
def perceive_plate(rig, rng, R_known=None) -> ObjectState:
    """Plate features from one stereo measurement: table plane (RANSAC), rim circle (least squares on the hull of the raised points),
    lip top = 95th percentile height in the outer band, rim slope = height vs radius fit in 0.7-0.95 R (as thinobj/perception/scene.py)."""
    env, s = rig.env, rig.s
    L, Rr, depth_gt, mask = rig.capture()
    if mask.sum() < 50:
        raise PerceptionError("plate mask empty")
    depth, ok, _ = sgbm_depth(L, Rr, rig.f_px, s.baseline, s)
    valid = ok & np.isfinite(depth_gt) & (depth_gt > 0)
    P = backproject(depth, rig.R, rig.cams["left"][1], rig.f_px, s.height, s.width)
    tz = env.cfg.table_z
    grown = ndimage.binary_dilation(mask, iterations=6)
    tbl = (np.abs(P[..., 2] - tz) < 0.05) & ~grown & valid
    ys, xs = np.nonzero(tbl)
    if len(ys) < 100:
        raise PerceptionError("too few table points")
    if len(ys) > 4000:
        sel = rng.choice(len(ys), 4000, replace=False)
        ys, xs = ys[sel], xs[sel]
    n, d0 = fit_plane_ransac(P[ys, xs], s.ransac_iters, s.ransac_thresh, rng)
    obj = ndimage.binary_erosion(mask, iterations=1) & valid
    Q = P[obj]
    h = Q @ n + d0
    Q, h = Q[h > 0.002], h[h > 0.002]
    if len(Q) < 50:
        raise PerceptionError("too few plate points")
    import cv2
    # circle from the outline points over the table only: past the free edge SGBM smears the rim against the floor far below
    # (push_rim, rim 0-50 mm past the edge: R read 139-158 mm for 114.6). Outline = the outermost point per 2 deg bearing
    c0 = Q[:, :2].mean(0)
    d = Q[:, :2] - c0
    b = np.floor((np.arctan2(d[:, 1], d[:, 0]) + np.pi) / np.deg2rad(2)).astype(int)
    rr = np.hypot(d[:, 0], d[:, 1])
    outline = []
    for k in np.unique(b):
        i = np.flatnonzero(b == k)
        outline.append(Q[i[np.argmax(rr[i])], :2])
    outline = np.array(outline)
    on_table = outline[outline[:, 1] < env.edge_y - 0.004]
    hull = on_table if len(on_table) >= 20 else cv2.convexHull(Q[:, :2].astype(np.float32))[:, 0].astype(float)
    A = np.c_[2 * hull, np.ones(len(hull))]
    sol = np.linalg.lstsq(A, (hull ** 2).sum(1), rcond=None)[0]
    cx, cy = sol[:2]
    R = float(np.sqrt(sol[2] + cx * cx + cy * cy))
    if R_known is not None and len(on_table) >= 20:
        # the radius does not change: an arc cut by the edge fixed R badly (80-110 mm for 114.6), so only the centre is fitted
        R, c_ = float(R_known), np.array([cx, cy])
        for _ in range(20):                                    # Gauss-Newton on |p - c| = R
            d = on_table - c_
            n_ = np.linalg.norm(d, axis=1)
            J = -d / n_[:, None]
            c_ = c_ - np.linalg.lstsq(J, n_ - R, rcond=None)[0]
        cx, cy = c_
    r = np.hypot(Q[:, 0] - cx, Q[:, 1] - cy)
    # radial profile: median height per 2 mm ring. SGBM smears the rim against the floor behind the table edge: the upper tail of the
    # outer band reads 3-16 mm above the lip (95th percentile; rendered depth: the lip itself); ring medians are within ~1-2 mm
    edges = np.arange(0.5 * R, 1.05 * R, 0.002)
    rc, hm = [], []
    for lo_, hi_ in zip(edges[:-1], edges[1:]):
        sel = (r >= lo_) & (r < hi_)
        if sel.sum() >= 20:
            rc.append((lo_ + hi_) / 2)
            hm.append(np.median(h[sel]))
    rc, hm = np.array(rc), np.array(hm)
    if len(hm) < 5:
        raise PerceptionError("no rim profile")
    # lip = median of the outer ring medians (0.88-1.0 R). White FlatLab plates are textureless inside: SGBM fills the bowl from the
    # rim (Plate5/6 read 23-25 mm over the whole plate, with 40-58 mm blobs); the outer rings are textured by the rim edge
    outer = (rc >= 0.88 * R) & (rc <= 1.0 * R)
    if outer.sum() < 2:
        raise PerceptionError("no lip rings")
    h_e = float(hm[outer].max())          # 5 plates: -0.8 ... +1.2 mm (median of the rings: -3 mm on sloped rims)
    band = (rc > 0.7 * R) & (rc < 0.95 * R)
    slope_ok = False
    if band.sum() >= 3:
        k, b0 = np.polyfit(rc[band], hm[band], 1)
        res = hm[band] - (k * rc[band] + b0)
        ang = np.degrees(np.arctan(k))
        slope_ok = 10.0 <= ang <= 45.0 and float(np.abs(res).max()) < 0.004
    alpha = float(np.arctan(k)) if slope_ok else np.deg2rad(RIM_SLOPE_DEFAULT)
    return ObjectState(pos=np.array([cx, cy, tz + h_e / 2]), yaw=0.0, thickness=h_e, size=(R,), edge_y=env.edge_y, table_z=tz,
                       shape="plate", extra=dict(plate_radius=R, rim_slope=alpha, slope_measured=bool(slope_ok), h_e=h_e,
                                                 mask_px=int(mask.sum())))


# ------------------------------------------------------------------------------------------------ applicability (thinobj/skills/base.py)
H_MIN_FLAT = 0.007                       # GripperSpec.h_min_flat (MuJoCo 9.3 calibration)
H_MIN_SHORT = ((0.030, 0.0018), (0.050, 0.0028))
W_MAX, DELTA = 0.080, 0.005
LIP_T_ASSUMED, GAP_MIN, LIP_EDGE_MAX = 0.004, 0.018, 0.015


def h_min(length):
    for Lm, h in H_MIN_SHORT:
        if length <= Lm:
            return h
    return H_MIN_FLAT


def wrap_half_pi(a):
    return float((a + np.pi / 2) % np.pi - np.pi / 2)


def pinch_geometry(s: ObjectState):
    """(grasp xy, hand yaw phi, grasp width, length). R = rotz(phi) R_DOWN closes along rotz(phi) x."""
    if s.shape == "disk":
        return np.array(s.pos[:2]), 0.0, 2 * s.size[0], 2 * s.size[0]
    hx, hy = s.size
    phi = s.yaw if hx <= hy else s.yaw + np.pi / 2
    return np.array(s.pos[:2]), wrap_half_pi(phi), 2 * min(hx, hy), 2 * max(hx, hy)


APPLICABLE = {}        # shape -> (skill, check(ObjectState) -> reasons); scenes in other modules (skill_pen.py)


def applicable(skill, s: ObjectState):
    own = [sh for sh, (sk, _) in APPLICABLE.items() if sk == skill]
    if s.shape in APPLICABLE or own:
        if s.shape not in own:
            return [f"not_{own[0]}" if own else f"{s.shape}_needs_{APPLICABLE[s.shape][0]}"]
        return APPLICABLE[s.shape][1](s)
    if (skill == "cloth_pinch") != (s.shape == "cloth"):
        return ["cloth" if s.shape == "cloth" else "not_cloth"]
    if skill == "cloth_pinch":
        return []
    if skill == "direct_pinch":
        if s.shape == "plate":
            return ["plate"]
        _, _, W, Lg = pinch_geometry(s)
        m = {"h_e": s.thickness - h_min(Lg), "width": (W_MAX - DELTA) - W}
    else:
        if s.shape != "plate":
            return ["no_lip"]
        if skill == "push_rim":
            R = s.extra["plate_radius"]
            m = {"com_margin": (R - PUSH_OVERHANG) - COM_MARGIN, "h_e": s.extra["h_e"] - PUSH_H_MIN}
            return [k for k, v in m.items() if v < 0]
        lip_y = s.pos[1] + s.extra["plate_radius"]
        m = {"lip_gap": (s.extra["h_e"] - LIP_T_ASSUMED) - GAP_MIN, "lip_to_edge": LIP_EDGE_MAX - (s.edge_y - lip_y)}
    return [k for k, v in m.items() if v < 0]


# ------------------------------------------------------------------------------------------------ skill A: direct pinch
TOUCH_N, BACKOFF, DESCEND_STEP = 3.0, 0.001, 0.0015
SLOW_ZONE, SLOW_STEP = 0.006, 0.0005
TIP_BELOW_TCP = 0.009                    # finger tips end 9 mm past the TCP (skill_c.TCP_OFFSET note)


class SCtx(C.Ctx):
    def __init__(self, env, rig, perception, seed):
        super().__init__(env)
        self.rig, self.perception = rig, perception
        self.rng = np.random.default_rng(seed)
        self.feat = None
        self.offset = np.zeros(3)        # first-attempt grasp error (9.6 perturbation)

    def measure(self):
        env = self.env
        if self.perception == "oracle":
            return env.object_state()
        if hasattr(env, "perceive"):                                  # cloth (skill_cloth.ClothEnv)
            s = env.perceive(self.rig, self.rng)
            if _DBG:
                print("[dbg] measure err mm", round(1000 * float(np.linalg.norm(s.pos[:2] - env.object_state().pos[:2])), 1), flush=True)
            return s
        for k in range(3):
            try:
                if env.scene in ("plate", "plate_push"):
                    s = perceive_plate(self.rig, self.rng, R_known=getattr(self, "R_plate", None) if env.scene == "plate_push" else None)
                    if env.scene == "plate_push" and getattr(self, "R_plate", None) is None:
                        self.R_plate = s.extra["plate_radius"]          # first view: the plate is wholly on the table
                    return s
                s = perceive(self.rig, self.rng, source="sgbm")
                s.shape = "disk" if s.shape == "disk" else "box"
                return s
            except PerceptionError:
                if k == 2:
                    raise


def pinch_approach(ctx):
    xy, phi, _, _ = pinch_geometry(ctx.feat)
    ctx.grasp_xy = xy + ctx.offset[:2]
    ctx.R_grasp = rotz(phi) @ R_DOWN
    tz = ctx.env.cfg.table_z
    top = tz + max(ctx.cfg.transit_dz, ctx.feat.thickness + 0.03)
    cur = ctx.env.tcp()[0]
    ok = yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], top)]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from C.move(ctx, np.array([*ctx.grasp_xy, top]), ctx.R_grasp, -1.0, tol=0.005, max_steps=300))
    if not ok:
        ctx.info["fail_reason"] = "approach_unreachable"
    return ok


def pinch_descend(ctx):
    env = ctx.env
    tz = env.cfg.table_z
    z = env.tcp()[0][2]
    env.tare()
    for _ in range(200):
        ft, fo = (0.0, 0.0) if env.SENSORS else (env.contact_forces()[0], env.object_force())
        if env.touching(TOUCH_N) if env.SENSORS else ft > TOUCH_N or fo > TOUCH_N:       # sensors: the force does not tell on what
            ctx.info["touch_z"] = float(env.tcp()[0][2] - tz)
            ctx.info["touch_on"] = "?" if env.SENSORS else "table" if ft > TOUCH_N else "object"
            yield from C.move(ctx, np.array([*ctx.grasp_xy, env.tcp()[0][2] + BACKOFF]), ctx.R_grasp, -1.0, speed=0.3, tol=0.002,
                              max_steps=30)
            return True
        # last SLOW_ZONE above the table plane at SLOW_STEP: full-speed touch-downs overshot the 40 N table limit on 4/50 nominal
        # episodes (wide objects, seed 990004: the tracking lag left the target mm below the tip at the 3 N touch)
        step = SLOW_STEP if z - TIP_BELOW_TCP - tz < SLOW_ZONE else DESCEND_STEP
        z = max(z - step, tz + TIP_BELOW_TCP - 0.004)
        env.step(np.array([*ctx.grasp_xy, z]), ctx.R_grasp, -1.0, speed=0.3)
        yield
    ctx.info["fail_reason"] = "no_touch"
    return False


def _close(ctx, min_w):
    pos = ctx.env.tcp()[0].copy()
    for _ in range(ctx.cfg.close_steps):
        ctx.env.step(pos, ctx.R_grasp, 1.0)
        yield
    w = ctx.env.gripper_width()
    ctx.info["grip_width"] = w
    if w <= min_w:
        ctx.info["fail_reason"] = "miss"
        return False
    return True


def pinch_close(ctx):
    return (yield from _close(ctx, 0.5 * pinch_geometry(ctx.feat)[2]))


def pinch_lift(ctx):
    cur = ctx.env.tcp()[0].copy()
    ok = yield from C.move(ctx, cur + np.array([0, 0, 0.10]), ctx.R_grasp, 1.0, speed=0.4, tol=0.01, max_steps=200)
    ok = ok or ctx.env.lifted()
    if not ok:
        ctx.info["fail_reason"] = "lift"
    return ok


def hold(ctx):
    pos = ctx.env.tcp()[0].copy()
    for _ in range(ctx.cfg.hold_steps):
        if ctx.env.believes_success() and not ctx.env.SENSORS:      # sensors: watch the grip over the whole hold
            return True
        ctx.env.step(pos, ctx.R_grasp, 1.0)
        yield
    if not ctx.env.believes_success():
        ctx.info["fail_reason"] = "dropped"
        return False
    return True


# ------------------------------------------------------------------------------------------------ rim lift
OPEN_HALF = 0.008                        # per finger: ~16 mm opening (MuJoCo: 8 close increments)
INSERT = 0.012
Z_OFFSET = 0.004
PITCH_MAX = 90.0                         # deg, cap on the hand pitch (= measured rim slope)


def _axisangle_R(v):
    th = np.linalg.norm(v)
    if th < 1e-9:
        return np.eye(3)
    k = v / th
    K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(th) * K + (1 - np.cos(th)) * K @ K


def lip_frame(ctx):
    s = ctx.feat
    c = np.array(s.pos[:2])
    u = ctx.env.base_xy - c
    u /= np.linalg.norm(u)
    R = s.extra["plate_radius"]
    alpha = min(s.extra.get("rim_slope", np.deg2rad(20.0)), np.deg2rad(PITCH_MAX))
    z_mid = ctx.env.cfg.table_z + s.extra["h_e"] - LIP_T_ASSUMED / 2 + Z_OFFSET
    return c + R * u + ctx.offset[:2], u, alpha, z_mid + ctx.offset[2]


def rim_R(ctx, lip_xy, u, alpha):
    Rh = ctx.env.yawed(R_PINCH, lip_xy)
    lateral = np.cross([u[0], u[1], 0.0], [0, 0, 1.0])
    for sgn in (1, -1):
        Rt = _axisangle_R(sgn * alpha * lateral) @ Rh
        if Rt[2, 2] < 0:
            return Rt
    return Rh


def rim_approach(ctx):
    env, c = ctx.env, ctx.cfg
    lip_xy, u, alpha, z_mid = lip_frame(ctx)
    ctx.R_grasp = rim_R(ctx, lip_xy, u, alpha)
    d_out = np.array([u[0] * np.cos(alpha), u[1] * np.cos(alpha), np.sin(alpha)])
    ctx.rim_pre = np.array([*lip_xy, z_mid]) + 0.05 * d_out
    ctx.rim_in = np.array([*lip_xy, z_mid]) - INSERT * d_out
    tz = c.table_z
    top, transit = tz + c.rot_dz, tz + c.transit_dz
    out = np.array([*(lip_xy + 0.10 * u), transit])
    rot = np.array([*(lip_xy + 0.10 * u), top])
    Rmid = env.yawed(R_MID, rot[:2])
    cur = env.tcp()[0]
    ok = yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], transit)]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from C.move(ctx, out, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, rot, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, rot, Rmid, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, rot, ctx.R_grasp, -1.0, tol=0.01, max_steps=300))
    if ok:
        env.open_target = OPEN_HALF
        for _ in range(15):
            env.step(rot, ctx.R_grasp, -1.0)
            yield
        ctx.info["open_width"] = env.gripper_width()
    ok = ok and (yield from C.move(ctx, ctx.rim_pre, ctx.R_grasp, -1.0, tol=0.004, max_steps=300))
    if not ok:
        ctx.info["fail_reason"] = "approach_unreachable"
    return ok


def rim_insert(ctx):
    ok = yield from C.move(ctx, ctx.rim_in, ctx.R_grasp, -1.0, speed=0.3, tol=0.004, max_steps=150)
    ctx.info["insert_ok"] = bool(ok)
    return True


def rim_close(ctx):
    return (yield from _close(ctx, 0.0015))


def rim_lift(ctx):
    _, u, _, _ = lip_frame(ctx)
    cur = ctx.env.tcp()[0].copy()
    ok = yield from C.move(ctx, cur + np.array([0, 0, 0.03]), ctx.R_grasp, 1.0, speed=0.2, tol=0.008, max_steps=80)
    tgt = cur + np.array([0.04 * u[0], 0.04 * u[1], ctx.cfg.lift_height + ctx.feat.extra["plate_radius"]])
    ok = (yield from C.move(ctx, tgt, ctx.R_grasp, 1.0, speed=0.3, tol=0.01, max_steps=250)) or ok
    ok = ok or ctx.env.lifted()
    if not ok:
        ctx.info["fail_reason"] = "lift"
    return ok


# ------------------------------------------------------------------------------------------------ push_rim: push the plate over the edge, pinch
# FlatLab plates have no lip hanging above the table (docs/isaac_beceriler_notlar.md: the underside is a 25-38 deg wall down to the
# table), so rim_lift's lower finger has no room. As skill C: push the plate until its near rim overhangs the free table edge, then a
# horizontal hand from beyond the edge (fingers close vertically, the lower finger below the table plane) pinches the overhanging rim.
# The push is from INSIDE the bowl: closed fingers at PUSH_Z_FRAC of the lip height over the plate centre move toward the edge and push
# the near inner wall (its surface faces the pusher and up: pushing it presses the plate down; the outer wall faces down: a push from
# behind would lift the plate). Measure -> push the missing overhang -> re-measure, at most PUSH_ROUNDS.
import os as _os
_DBG = bool(_os.environ.get("SKDBG"))
PUSH_OVERHANG = 0.050                     # near rim past the table edge (m). Sweep (oracle, nominal, seeds 940000-1 x 5 plates, z 0.65):
                                          # 40 mm 6/10 with 2 first-try (retries succeeded after the failed lift had pulled the plate
                                          # further out), 50 mm 6/10 all first-try, 60 mm 3/10 (5 infeasible: com_margin)
GRIP_EDGE_CLEAR = 0.005                   # finger tips this far outside the table edge: with the tips at the edge (skill C's
                                          # pad_tcp_offset) the lower finger closed onto the table corner, not the rim (grip 30-55 mm,
                                          # the plate held by the upper pad's tip only and rotated out on the lift)
PUSH_OVER_TOL = 0.005
PUSH_ROUNDS = 6                           # 4: 13/50 nominal first tries stopped short (heavy plates slip under the tips)
PUSH_Z_FRAC = 0.42                        # pusher tip height / lip height (floor <= 0.33 H on the 5 plates' meshes)
PUSH_TOUCH_N = 1.0                        # pusher-plate contact force that marks the wall (N)
PUSH_RW0 = 0.65                           # first wall radius guess / R (the 5 meshes: inner wall at 0.42 H between 0.55 and 0.75 R)
PUSH_PRESS = 0.003                        # tips pressed this far below the touch point (normal force for the drag)
PUSH_BACK = 0.0                           # drag point: this fraction of R from the centre, away from the edge
PUSH_DRAG_STEP = 0.002                    # m per control step (0.04 m/s)
PUSH_EXTRA = 0.004                        # pushed past the touch point + missing overhang (the hand lags ~7 mm at push speed)
COM_MARGIN = 0.03                         # plate centre stays this far inside the edge
PUSH_H_MIN = 0.012
PINCH_Z_FRAC = 0.65                       # grip centre / lip height. The fingers are coupled (equal joint angles): the first pad to
                                          # touch stops both. Sweep at 40 mm overhang: 0.45 4/10, 0.65 6/10, 0.8 5/10


def _overhang(s):
    return float(s.pos[1] + s.extra["plate_radius"] - s.edge_y)


def push_rim_push(ctx):
    """Drag the plate toward the edge by friction: closed finger tips descend on the plate floor near its centre until contact
    (TOUCH_N), press PUSH_PRESS deeper and move toward the edge by the missing overhang; lift, re-measure, repeat. A horizontal push on
    the inner wall rode over it (the plate moved 13-54 % of the command); the drag needs no wall or floor height estimate."""
    env, c = ctx.env, ctx.cfg
    tz = c.table_z
    transit = tz + max(c.transit_dz, ctx.feat.extra["h_e"] + 0.03)
    R_push = env.yawed(R_DOWN, ctx.feat.pos[:2])
    s = ctx.feat
    for k in range(int(PUSH_ROUNDS) + 1):
        if k:
            s = ctx.feat = ctx.measure()
        over = _overhang(s)
        ctx.info.setdefault("overhang_log", []).append(round(1000 * over, 1))
        if _DBG:
            t = env.object_state()
            print(f"[dbg] round {k} perceived over {1000*over:.1f} R {1000*s.extra['plate_radius']:.1f} cy {1000*s.pos[1]:.1f} | true over "
                  f"{1000*_overhang(t):.1f} R {1000*t.extra['plate_radius']:.1f} cy {1000*t.pos[1]:.1f}", flush=True)
        if over >= PUSH_OVERHANG - PUSH_OVER_TOL:
            ctx.info["overhang"] = over
            return True
        if k == PUSH_ROUNDS:
            break
        cx, cy = s.pos[:2]
        px, py = cx, cy - PUSH_BACK * s.extra["plate_radius"]
        need = PUSH_OVERHANG - over
        cur = env.tcp()[0]
        ok = yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], transit)]), C.cur_R(ctx), 1.0, tol=0.01, max_steps=150)
        ok = ok and (yield from C.move(ctx, np.array([px, py, transit]), R_push, 1.0, tol=0.006, max_steps=300))
        if not ok:
            ctx.info["fail_reason"] = "push_unreachable"
            return False
        env.tare()
        z, touched = env.tcp()[0][2], False
        for _ in range(120):
            if env.touching(TOUCH_N):
                touched = True
                break
            z = max(z - (SLOW_STEP if z - TIP_BELOW_TCP - tz < 0.012 else DESCEND_STEP), tz + TIP_BELOW_TCP)
            env.step(np.array([px, py, z]), R_push, 1.0, speed=0.3)
            yield
        if not touched:
            ctx.info["fail_reason"] = "push_no_touch"
            return False
        zp = env.tcp()[0][2] - PUSH_PRESS
        y_end = py + need + PUSH_EXTRA
        y = env.tcp()[0][1]
        for _ in range(5):
            env.step(np.array([px, y, zp]), R_push, 1.0, speed=0.3)
            yield
        while y < y_end:
            y = min(y + PUSH_DRAG_STEP, y_end)
            env.step(np.array([px, y, zp]), R_push, 1.0, speed=c.push_speed)
            ctx.info["push_steps"] = ctx.info.get("push_steps", 0) + 1
            yield
        for _ in range(8):
            env.step(np.array([px, y_end, zp]), R_push, 1.0, speed=c.push_speed)
            yield
        yield from C.move(ctx, np.array([px, y_end, transit]), R_push, 1.0, speed=0.5, tol=0.01, max_steps=100)
        if _DBG:
            print(f"[dbg] round {k} over {1000*over:.1f} need {1000*need:.1f} plate_dy {1000*(env.object_state().pos[1]-cy):.1f} "
                  f"f_table_peak {env.f_table_peak:.1f}", flush=True)
    ctx.info["overhang"] = over
    ctx.info["fail_reason"] = "push_short"
    return False


def push_rim_align(ctx):
    env, c = ctx.env, ctx.cfg
    s = ctx.feat
    tz = c.table_z
    xs = s.pos[0] + ctx.offset[0]
    zc = tz + PINCH_Z_FRAC * s.extra["h_e"] + ctx.offset[2]
    ctx.grasp_xy = np.array([xs, s.edge_y + TIP_BELOW_TCP + GRIP_EDGE_CLEAR + ctx.offset[1]])
    transit, top = tz + c.transit_dz + s.extra["h_e"], tz + c.rot_dz
    out = np.array([xs, s.edge_y + 0.10, transit])
    rot = np.array([xs, s.edge_y + 0.10, top])
    ctx.R_grasp = env.yawed(R_PINCH, [xs, s.edge_y + 0.01])
    cur = env.tcp()[0]
    ok = yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], transit)]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from C.move(ctx, out, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, rot, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, rot, env.yawed(R_MID, rot[:2]), -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, rot, ctx.R_grasp, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from C.move(ctx, np.array([xs, s.edge_y + 0.07, zc]), ctx.R_grasp, -1.0, tol=0.004, max_steps=300))
    if not ok:
        ctx.info["fail_reason"] = "align_unreachable"
    return ok


def push_rim_insert(ctx):
    zc = ctx.env.tcp()[0][2]
    ok = yield from C.move(ctx, np.array([*ctx.grasp_xy, zc]), ctx.R_grasp, -1.0, speed=0.5, tol=0.006, max_steps=120)
    ctx.info["insert_ok"] = bool(ok)
    return True


def push_rim_close(ctx):
    ok = yield from _close(ctx, 0.002)
    if _DBG:
        env = ctx.env
        m = np.asarray(env.contacts.get_contact_force_matrix(dt=1.0 / env.cfg.physics_hz))
        names = [p.split("/")[-1] for p in env.contacts.prim_paths]
        q = env.robot.get_dof_positions().numpy()[0, 7:]
        hits = {n: (round(float(np.linalg.norm(m[i, 0])), 1), round(float(np.linalg.norm(m[i, 1])), 1)) for i, n in enumerate(names)
                if np.abs(m[i]).sum() > 0.1}
        t = env.tcp()
        print(f"[dbg] close: finger q {np.round(1000*q,1)} tcp {np.round(1000*(t[0]-[0, env.edge_y, env.cfg.table_z]),1)} (rel edge/table, mm) "
              f"contacts (table, object) N {hits} plate z {1000*(env.object_state().pos[2]-env.cfg.table_z):.1f}", flush=True)
    return ok


def push_rim_lift(ctx):
    c = ctx.cfg
    cur = ctx.env.tcp()[0].copy()
    out = cur + np.array([0, 0.02, 0])
    yield from C.move(ctx, out, ctx.R_grasp, 1.0, speed=0.3, tol=0.006, max_steps=60)
    top = out + np.array([0, 0, c.lift_height_eef + ctx.feat.extra["plate_radius"]])
    ok = yield from C.move(ctx, top, ctx.R_grasp, 1.0, speed=0.4, tol=0.01, max_steps=200)
    ok = ok or ctx.env.lifted()
    if not ok:
        ctx.info["fail_reason"] = "lift"
    return ok


SKILLS = {"direct_pinch": [("approach", pinch_approach), ("descend", pinch_descend), ("close", pinch_close), ("lift", pinch_lift),
                           ("hold", hold)],
          "rim_lift": [("approach", rim_approach), ("insert", rim_insert), ("close", rim_close), ("lift", rim_lift), ("hold", hold)],
          "push_rim": [("push", push_rim_push), ("align", push_rim_align), ("insert", push_rim_insert), ("close", push_rim_close),
                       ("lift", push_rim_lift), ("hold", hold)]}
HOLD_PHASES = ("lift", "hold")


# ------------------------------------------------------------------------------------------------ closed loop (9.6 SkillLoop)
def backoff(ctx):
    env = ctx.env
    env.open_target = FINGER_OPEN
    pos, R, _ = env.tcp()
    for _ in range(10):
        env.step(pos, R, -1.0)
        yield
    yield from C.move(ctx, pos + np.array([0.0, 0.0, 0.08]), R, -1.0, speed=0.5, tol=0.01, max_steps=80)
    if hasattr(env, "perceive"):                           # cloth: back to the start joint posture (also the pen scene)
        yield from env.home_joints()
        return
    pos = env.tcp()[0].copy()
    for _ in range(15):
        env.step(pos, R, -1.0)
        yield


def _seen(ctx):
    """For the log: where the hand met something (mm of the finger tips over the table) and how far the fingers closed"""
    i = ctx.info
    return {k: round(1000 * (i[n] - d), 1) for k, n, d in (("touch_mm", "touch_z", TIP_BELOW_TCP), ("grip_mm", "grip_width", 0.0)) if n in i}


def run_skill_episode(env, rig, skill, seed, asset, perception="sgbm", recovery=True, monitor=True, offset_mm=0.0, max_retries=2,
                      max_steps=2400, on_step=None, reset=True):
    """One episode of `skill` on `asset`. offset_mm > 0: the first attempt's grasp point is moved that far in a random horizontal
    direction (9.6); the restart uses the new measurement without it. reset=False: the scene is already set (isaac/e2e.py)."""
    if reset:
        env.reset(seed, asset)
    ctx = SCtx(env, rig, perception, seed)
    prng = np.random.default_rng(seed + 7)
    a = prng.uniform(-np.pi, np.pi)
    ctx.offset = np.array([np.cos(a), np.sin(a), 0.0]) * offset_mm * 1e-3
    log, result, attempt = [], None, 0
    feat_err = None
    while result is None:
        try:
            ctx.feat = ctx.measure()
        except PerceptionError:
            result = "fail:perception" if attempt == 0 else "fail:remeasure"
            break
        if attempt == 0:
            t = env.object_state()
            feat_err = dict(pos_mm=float(1000 * np.linalg.norm(ctx.feat.pos[:2] - t.pos[:2])),
                            h_mm=float(1000 * ((ctx.feat.extra.get("h_e", ctx.feat.thickness)) - t.extra.get("h_e", t.thickness))))
        why = applicable(skill, ctx.feat)
        if why:
            result = f"fail:infeasible:{','.join(why)}" if attempt == 0 else f"fail:{log[-1]['reason']}_infeasible"
            break
        reason, source, w_closed, lost = None, "skill", None, 0
        for name, prim in SKILLS[skill]:
            gen = prim(ctx)
            try:
                while True:
                    next(gen)
                    if on_step:
                        on_step(env)
                    if env.safety_reason:
                        reason = "safety"
                        if _DBG:
                            print("[dbg] safety in", name, "attempt", attempt, "tcp", np.round(env.tcp()[0], 3), flush=True)
                        break
                    if env.steps >= max_steps:
                        reason = "max_steps"
                        break
                    if monitor and name in HOLD_PHASES:
                        w = env.gripper_width()
                        w_closed = w if w_closed is None else w_closed
                        lost = lost + 1 if w < (getattr(env, "LOST_W", None) or 0.5 * w_closed) else 0
                        if lost >= 5:
                            reason, source = "grasp_lost", "monitor"
                            break
            except StopIteration as e:
                if not e.value:
                    reason = ctx.info.pop("fail_reason", name)
            if reason:
                break
        if reason is None:
            result = "success" if env.believes_success() else None
            if result is None:
                reason = "dropped"
        if result:
            break
        if reason == "safety":
            env.cfg.safety = False
            try:
                for _ in C.retreat(ctx):
                    pass
            finally:
                env.cfg.safety = True
            result = f"safety:{env.safety_reason}"
            break
        if reason == "max_steps" or not recovery or attempt >= max_retries:
            log.append(dict(step=env.steps, attempt=attempt + 1, source=source, reason=reason, action="stop", **_seen(ctx)))
            result = f"fail:{reason}"
            break
        attempt += 1
        log.append(dict(step=env.steps, attempt=attempt, source=source, reason=reason, action="reopen_backoff_remeasure", **_seen(ctx)))
        ctx.offset = np.zeros(3)
        for _ in backoff(ctx):
            if on_step:
                on_step(env)
    ok = bool(env.success())
    return dict(success=ok, believed=result == "success", result=result if not (result == "success" and not ok) else "fail:hold", steps=env.steps, seed=seed,
                skill=skill, retries=attempt, log=log, feat_err=feat_err, f_table_peak=env.f_table_peak, f_other_peak=env.f_other_peak,
                **env.obj_info, **{k: v for k, v in ctx.info.items() if isinstance(v, (int, float, str, bool))})

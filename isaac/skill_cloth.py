"""Isaac Sim port of skill G (thinobj/skills/cloth_pinch.py, docs/kumas_notlar.md): pinch-gather a flat cloth.

Cloth = a FlatLab Fabric/Scarf mesh (257 x 257 grid, no physics in the asset) decimated to a 33 x 33 grid, scaled so the long side
is 16-20 cm (MuJoCo: 16.8 cm) and simulated as a PhysX surface deformable body (PhysxSurfaceDeformableBodyAPI). Surface
deformables need GPU dynamics: the scene enables it, the robot keeps the CPU tensor API (measured: both run together).
The FlatLab visual material (MDL) is referenced from the asset and bound to the simulated mesh with the decimated UVs.

The skill (as MuJoCo): the open hand comes down over the pinch point until a vertical force is felt (from the joint torques: the
finger-cloth contacts are not in the rigid contact report, and the cloth gives no measurable force before the table carries the
hand), presses, closes the fingers (the cloth is gathered between them), lifts 12 cm and holds. Success (MuJoCo's criterion): at
least 30 % of the cloth vertices 1 cm above the table, the hand above 8 cm, the opening below 15 mm.
Must be imported after SimulationApp has started.
"""
from __future__ import annotations

import os

import numpy as np

import skill_c as C
import skills_ab as S
from perception import PerceptionError, backproject, fit_plane_ransac, sgbm_depth
from skill_c import R_DOWN, ObjectState, rotz

CLOTH_OBJECTS = ("Fabric/Fabric1", "Fabric/Fabric2", "Fabric/Fabric3", "Fabric/Fabric4", "Scarf/Scarf1")
CLOTH_LONG = (0.16, 0.20)           # long side (m); MuJoCo 16.8 cm
CLOTH_THICK = 0.002                 # surface thickness (m); MuJoCo 1.5-4 mm
CLOTH_GRID_STEP = 8                 # 257 x 257 FlatLab grid -> 33 x 33
CLOTH_MASS = (0.01, 0.03)           # kg
CLOTH_FRICTION = 0.3                # MuJoCo: the cloth slides on the table at 0.3
LIFT_FRAC, LIFT_DZ_VERT, HAND_MIN_Z, BLOCKED_W = 0.30, 0.010, 0.08, 0.015
TOUCH_N = 6.0                       # rise of the estimated vertical force that ends the descent (N, MuJoCo value)
PRESS = -0.001                      # commanded depth below the felt contact while closing. MuJoCo: +3.5 mm (the felt contact
                                    # was the cloth). Isaac: the contact felt is the table (the 2 mm cloth yields): +3.5 mm pressed
                                    # the hand into the table at 80-90 N (safety stop); the tips close 1 mm above it
LIFT_DZ = 0.12
SELF_COLLISION = 0.0                 # 1 = on. On (with speculative CCD): the hand could not rise with the gathered fold (lift 0/5)
SPEC_CCD = 0.0
MISS_W = 0.002                      # opening after the close below this: nothing between the fingers


class ClothEnv(S.SkillEnv):
    LOST_W = MISS_W          # grasp monitor: the opening narrows while a cloth fold is lifted (25 -> 7 mm): lost = fingers shut
    def __init__(self, cfg):
        super().__init__(cfg, "cloth")
        import omni.usd
        from pxr import PhysxSchema, UsdGeom, UsdPhysics
        stage = omni.usd.get_context().get_stage()
        sc = [p for p in stage.Traverse() if p.IsA(UsdPhysics.Scene)][0]
        api = PhysxSchema.PhysxSceneAPI.Apply(sc)
        api.GetEnableGPUDynamicsAttr().Set(True)          # surface deformables run on the GPU only
        api.GetBroadphaseTypeAttr().Set("GPU")
        # second contact filter target for the robot contact view (the cloth is not a rigid body): a small static box far away
        cube = UsdGeom.Cube.Define(stage, "/World/FilterDummy")
        cube.CreateSizeAttr(0.01)
        UsdGeom.Xformable(cube).AddTranslateOp().Set((3.0, 3.0, -1.0))
        UsdPhysics.CollisionAPI.Apply(cube.GetPrim())
        self._grids = {}
        self.cloth_mesh = None

    # ---- scene
    def _grid(self, asset):
        if asset not in self._grids:
            from pxr import Usd, UsdGeom
            st = Usd.Stage.Open(self._asset_path(asset))
            m = [UsdGeom.Mesh(p) for p in st.Traverse() if p.IsA(UsdGeom.Mesh)][0]
            P = np.array(m.GetPointsAttr().Get(), dtype=float)
            st_pv = UsdGeom.PrimvarsAPI(m.GetPrim()).GetPrimvar("st")
            uv, interp = np.array(st_pv.Get(), dtype=float), st_pv.GetInterpolation()
            n = int(round(np.sqrt(len(P))))
            assert n * n == len(P), (asset, len(P))
            if interp != "vertex":                                   # faceVarying: per-vertex uv from the face corners
                idx = np.array(m.GetFaceVertexIndicesAttr().Get())
                if st_pv.IsIndexed():
                    uv = uv[np.array(st_pv.GetIndices())]
                uvv = np.zeros((len(P), 2))
                uvv[idx] = uv[: len(idx)]
                uv = uvv
            order = np.lexsort((P[:, 0], P[:, 1]))
            k = CLOTH_GRID_STEP
            G = P[order].reshape(n, n, 3)[::k, ::k]
            UV = uv[order].reshape(n, n, 2)[::k, ::k]
            mat = m.GetPrim().GetRelationship("material:binding").GetTargets()
            self._grids[asset] = (G, UV, str(mat[0]) if mat else None)
        return self._grids[asset]

    def reset(self, seed, asset=None):
        import omni.usd
        from omni.physx.scripts import deformableUtils, physicsUtils
        from pxr import Gf, PhysxSchema, Sdf, UsdGeom, UsdShade
        c = self.cfg
        self.rng = rng = np.random.default_rng(seed)
        asset = asset or c.object_pool[int(rng.integers(len(c.object_pool)))]
        G, UV, mat_path = self._grid(asset)
        L = rng.uniform(*CLOTH_LONG)
        ext = G.reshape(-1, 3).max(0) - G.reshape(-1, 3).min(0)
        s = L / max(ext[0], ext[1])
        mass = rng.uniform(*CLOTH_MASS)
        yaw = rng.uniform(-np.pi, np.pi)
        x = rng.uniform(*c.x_range)
        y = self.edge_y - rng.uniform(0.08, 0.11)                  # centre 8-11 cm inside the edge. 12-16 cm: at y 0.14 the stretched arm
                                                                   # stopped 12 mm under the approach height (approach_unreachable 5/5)
        stage = omni.usd.get_context().get_stage()
        if self.obj is not None or stage.GetPrimAtPath("/World/Thin").IsValid():
            self.world.stop()
            stage.RemovePrim("/World/Thin")
        root = "/World/Thin"
        xf = UsdGeom.Xform.Define(stage, root)
        skin = UsdGeom.Mesh.Define(stage, root + "/mesh")
        V = (G - G.reshape(-1, 3).mean(0)).reshape(-1, 3) * s
        V[:, 2] = 0.0
        m2 = G.shape[0]
        faces = []
        for i in range(m2 - 1):
            for j in range(m2 - 1):
                a = i * m2 + j
                faces += [a, a + 1, a + m2 + 1, a + m2]
        skin.CreatePointsAttr([Gf.Vec3f(*map(float, v)) for v in V])
        skin.CreateFaceVertexCountsAttr([4] * ((m2 - 1) ** 2))
        skin.CreateFaceVertexIndicesAttr(faces)
        pv = UsdGeom.PrimvarsAPI(skin.GetPrim()).CreatePrimvar("st", Sdf.ValueTypeNames.TexCoord2fArray, UsdGeom.Tokens.vertex)
        pv.Set([Gf.Vec2f(*map(float, u)) for u in UV.reshape(-1, 2)])
        if mat_path:                                                # the FlatLab material, referenced from the asset
            mp = f"/World/ClothMaterials/{asset.replace('/', '_')}"
            if not stage.GetPrimAtPath(mp).IsValid():
                stage.DefinePrim(mp).GetReferences().AddReference(self._asset_path(asset), Sdf.Path(mat_path))
            UsdShade.MaterialBindingAPI.Apply(skin.GetPrim()).Bind(UsdShade.Material(stage.GetPrimAtPath(mp)))
        physicsUtils.setup_transform_as_scale_orient_translate(skin)
        physicsUtils.set_or_add_translate_op(xf, Gf.Vec3f(float(x), float(y), float(c.table_z + 0.006)))
        physicsUtils.set_or_add_orient_op(xf, Gf.Quatf(float(np.cos(yaw / 2)), Gf.Vec3f(0.0, 0.0, float(np.sin(yaw / 2)))))
        deformableUtils.create_auto_surface_deformable_hierarchy(
            stage, root_prim_path=root, simulation_mesh_path=root + "/simMesh", cooking_src_mesh_path=skin.GetPath(),
            cooking_src_simplification_enabled=False, set_visibility_with_guide_purpose=True)
        prim = xf.GetPrim()
        prim.ApplyAPI("PhysxSurfaceDeformableBodyAPI")
        prim.GetAttribute("physxDeformableBody:selfCollision").Set(bool(SELF_COLLISION))
        prim.GetAttribute("physxDeformableBody:solverPositionIterationCount").Set(16)
        prim.GetAttribute("physxDeformableBody:enableSpeculativeCCD").Set(bool(SPEC_CCD))
        if prim.HasAttribute("omniphysics:mass"):
            prim.GetAttribute("omniphysics:mass").Set(float(mass))
        sim = stage.GetPrimAtPath(root + "/simMesh")
        sim.ApplyAPI(PhysxSchema.PhysxCollisionAPI)
        PhysxSchema.PhysxCollisionAPI(sim).GetRestOffsetAttr().Set(0.001)
        PhysxSchema.PhysxCollisionAPI(sim).GetContactOffsetAttr().Set(0.003)
        mpath = root + "/physmat"
        deformableUtils.add_surface_deformable_material(stage, mpath, dynamic_friction=CLOTH_FRICTION, surface_thickness=CLOTH_THICK,
                                                        surface_stretch_stiffness=1e4, surface_shear_stiffness=1.0,
                                                        surface_bend_stiffness=1e-3)
        physicsUtils.add_physics_material_to_prim(stage, prim, mpath)
        self.cloth_mesh = UsdGeom.Mesh(sim)
        self.cloth_xf = UsdGeom.Xformable(prim)
        self.obj = prim
        L2 = np.sort(ext[:2] * s)
        self.obj_info = dict(asset=asset, shape="cloth", thickness=CLOTH_THICK, half=(float(L2[1] / 2), float(L2[0] / 2)),
                             mass=float(mass), friction=CLOTH_FRICTION, x=float(x), y=float(y), yaw=float(yaw))
        if c.safety and self.contacts is None:
            from isaacsim.core.prims import RigidPrim as LegacyRigidPrim
            self.contacts = LegacyRigidPrim("/World/Franka/panda_(link[1-7]|hand|leftfinger|rightfinger)", name="robot_contacts",
                                            contact_filter_prim_paths_expr=["/World/Table", "/World/FilterDummy"],
                                            max_contact_count=256)
            self.world.scene.add(self.contacts)
        self._finish_reset_cloth()
        return self

    def _finish_reset_cloth(self):
        from isaacsim.core.experimental.prims import Articulation, RigidPrim
        c = self.cfg
        self.world.reset()
        self.robot = Articulation("/World/Franka")
        self.hand = RigidPrim("/World/Franka/panda_hand")
        n = self.robot.num_dofs
        mx = self.robot.get_dof_max_efforts().numpy().copy()
        mx[0, 7:] = c.grip_force
        self.robot.set_dof_max_efforts(mx)
        self._grip_eff = c.grip_force
        q = np.zeros((1, n))
        q[0, :7] = c.home_q
        q[0, 7:] = C.FINGER_OPEN
        self.robot.set_dof_positions(q)
        self.robot.set_dof_position_targets(q)
        self.q_cmd = q[0].copy()
        self.hand_index = self.robot.link_names.index("panda_hand")
        self.open_target = C.FINGER_OPEN
        self.air, self.steps = 0, 0
        self.safety_reason, self.f_table_peak, self.f_other_peak = "", 0.0, 0.0
        self._viol, self.f_spikes = 0, 0
        self.hold_needed = int(round(c.hold_time_s * c.control_hz))
        for _ in range(60):                                          # the cloth falls 6 mm and settles
            self._physics(self.substeps)

    def home_joints(self, n=60):
        """Retry posture reset (used by skills_ab.backoff): joint-space ramp back to home_q, then settle. Retrying from the backoff
        pose, the DLS IK carried the posture of the failed attempt: holding xy at the cloth (y 0.196, 52 cm from the base) the hand
        slid 4 cm away from the base during the descent and hit the table (130-220 N; 16/50 perturb_loop episodes were safety
        stops). From home_q the same target is reached as in the nominal runs."""
        q0 = self.robot.get_dof_positions().numpy()[0].copy()
        q1 = q0.copy()
        q1[:7] = self.cfg.home_q
        q1[7:] = C.FINGER_OPEN
        for k in range(n + 15):
            a = min(1.0, (k + 1) / n)
            a = a * a * (3 - 2 * a)
            self.robot.set_dof_position_targets((q0 + a * (q1 - q0))[None])
            self._physics(self.substeps)
            self.steps += 1
            if self.cfg.safety:
                self._check_safety()
            yield
        self.q_cmd = q1.copy()

    # ---- observation (ground truth: logging, oracle and success only)
    def cloth_points(self):
        P = np.asarray(self.cloth_mesh.GetPointsAttr().Get(), dtype=float)
        M = np.asarray(self.cloth_xf.ComputeLocalToWorldTransform(0), dtype=float)        # row-vector convention
        return P @ M[:3, :3] + M[3, :3]

    def lifted_fraction(self, W=None):
        W = self.cloth_points() if W is None else W
        return float((W[:, 2] > self.cfg.table_z + LIFT_DZ_VERT).mean())

    def object_state(self) -> ObjectState:
        W = self.cloth_points()
        c = W.mean(0)
        d = W[:, :2] - c[:2]
        ev, evec = np.linalg.eigh(d.T @ d)
        ax = evec[:, 1]
        yaw = float(np.arctan2(ax[1], ax[0]))
        u = d @ ax
        v = d @ np.array([-ax[1], ax[0]])
        return ObjectState(pos=c, yaw=yaw, thickness=CLOTH_THICK, size=(float(np.ptp(u) / 2), float(np.ptp(v) / 2)),
                           edge_y=self.edge_y, table_z=self.cfg.table_z, shape="cloth",
                           extra=dict(lifted_frac=self.lifted_fraction(W)))

    def object_height(self):
        """Pseudo height for the hold counter of ThinEdgeEnv.step: 1 m while MuJoCo's lift criterion holds, else 0."""
        if self.cloth_mesh is None:
            return 0.0
        ok = (self.lifted_fraction() >= LIFT_FRAC and self.tcp()[0][2] > self.cfg.table_z + HAND_MIN_Z
              and self.gripper_width() < BLOCKED_W)
        return 1.0 if ok else 0.0

    def object_force(self):
        return 0.0

    def vertical_force(self):
        """Upward force on the hand (N) from the joint efforts (as MuJoCo's vertical_force: torques through the Jacobian)."""
        tau = self.robot.get_dof_projected_joint_forces().numpy()[0, :7]
        J = self.robot.get_jacobian_matrices().numpy()[0, self.hand_index - 1][:, :7]
        return float(np.linalg.lstsq(J.T, tau, rcond=None)[0][2])

    # ---- perception (SGBM table plane + the object mask: a 2 mm cloth has no height to measure)
    def perceive(self, rig, rng) -> ObjectState:
        s = rig.s
        L, Rr, depth_gt, mask = rig.capture()
        if mask.sum() < 50:
            raise PerceptionError("cloth mask empty")
        depth, ok, _ = sgbm_depth(L, Rr, rig.f_px, s.baseline, s)
        valid = ok & np.isfinite(depth_gt) & (depth_gt > 0)
        P = backproject(depth, rig.R, rig.cams["left"][1], rig.f_px, s.height, s.width)
        tz = self.cfg.table_z
        from scipy import ndimage
        grown = ndimage.binary_dilation(mask, iterations=6)
        tbl = (np.abs(P[..., 2] - tz) < 0.05) & ~grown & valid
        ys, xs = np.nonzero(tbl)
        if len(ys) < 100:
            raise PerceptionError("too few table points")
        sel = rng.choice(len(ys), min(4000, len(ys)), replace=False)
        n, d0 = fit_plane_ransac(P[ys[sel], xs[sel]], s.ransac_iters, s.ransac_thresh, rng)
        # cloth pixels: rays through the mask intersected with the table plane (the cloth lies on it)
        v_, u_ = np.nonzero(ndimage.binary_erosion(mask, iterations=1))
        cam_p = rig.cams["left"][1]
        dirs = backproject(np.ones((s.height, s.width)), rig.R, np.zeros(3), rig.f_px, s.height, s.width)[v_, u_]
        t = -(cam_p @ n + d0) / (dirs @ n)
        X = cam_p + t[:, None] * dirs
        c = X.mean(0)
        dd = X[:, :2] - c[:2]
        ev, evec = np.linalg.eigh(dd.T @ dd)
        ax = evec[:, 1]
        u = dd @ ax
        v = dd @ np.array([-ax[1], ax[0]])
        top = float(np.percentile((P[mask & valid] @ n + d0), 95)) if (mask & valid).sum() > 20 else CLOTH_THICK
        return ObjectState(pos=np.array([c[0], c[1], tz]), yaw=float(np.arctan2(ax[1], ax[0])), thickness=max(top, 0.0),
                           size=(float(np.percentile(np.abs(u), 98)), float(np.percentile(np.abs(v), 98))), edge_y=self.edge_y,
                           table_z=tz, shape="cloth", extra={})


# ------------------------------------------------------------------------------------------------ skill G phases
def cloth_approach(ctx):
    s = ctx.feat
    ctx.grasp_xy = np.array(s.pos[:2]) + ctx.offset[:2]
    # closing axis across the cloth's long axis (MuJoCo theta.yaw = 0 is along it; the Isaac default gathers across the short side)
    a = (s.yaw + np.pi / 2 + np.pi / 2) % np.pi - np.pi / 2
    ctx.R_grasp = rotz(a) @ R_DOWN
    tz = ctx.cfg.table_z
    cur = ctx.env.tcp()[0]
    ok = yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], tz + 0.08)]), C.cur_R(ctx), -1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from C.move(ctx, np.array([*ctx.grasp_xy, tz + 0.08]), ctx.R_grasp, -1.0, speed=0.6, tol=0.01, max_steps=300))   # 6 mm: the hand sagged 6 mm short at y 0.14
    if S._DBG:
        print("[dbg] approach end ok", ok, "tcp", np.round(ctx.env.tcp()[0], 3), "target", np.round(ctx.grasp_xy, 3), "steps", ctx.env.steps, flush=True)
    if not ok:
        if S._DBG:
            t = ctx.env.tcp()
            print("[dbg] approach fail tcp", np.round(t[0], 3), "target", np.round(ctx.grasp_xy, 3), "yaw deg", round(np.degrees(a), 1),
                  "rot err", round(float(np.linalg.norm(C.rot_error(ctx.R_grasp, t[1]))), 3), flush=True)
        ctx.info["fail_reason"] = "approach_unreachable"
    return ok


def cloth_descend(ctx):
    """Down until the estimated vertical force rises TOUCH_N over its median in free slow descent (MuJoCo descend())."""
    env = ctx.env
    tz = env.cfg.table_z
    free = []
    for _ in range(300):
        p = env.tcp()[0]
        f = env.vertical_force()
        ft = env.contact_forces()[0]
        if (len(free) >= 13 and abs(f - np.median(free[5:13])) > TOUCH_N) or ft > S.TOUCH_N:
            ctx.info["touch_src"] = "torque" if ft <= S.TOUCH_N else "table"
            ctx.info["touch_z"] = float(p[2] - S.TIP_BELOW_TCP - tz)
            ctx.press_z = p[2] - PRESS
            if S._DBG:
                print("[dbg] touch", ctx.info["touch_src"], "z", round(ctx.info["touch_z"], 4), "f", round(f, 1), "ft", round(ft, 1), flush=True)
            return True
        if p[2] < tz + S.TIP_BELOW_TCP - 0.010:
            break
        # speed set from the measured hand height (as MuJoCo: target 3 cm below the hand at a capped speed); a commanded height
        # running ahead of the hand started the slow phase 15 mm early and the deceleration read as a touch (touch_z 36 mm)
        slow = p[2] - S.TIP_BELOW_TCP <= tz + 0.03
        if slow:
            free.append(f)
        env.step(np.array([*ctx.grasp_xy, p[2] - 0.03]), ctx.R_grasp, -1.0, speed=0.02 if slow else 0.3)
        yield
    ctx.info["fail_reason"] = "no_ground"
    return False


def cloth_close(ctx):
    env = ctx.env
    for _ in range(30):
        env.step(np.array([*ctx.grasp_xy, ctx.press_z]), ctx.R_grasp, 1.0, speed=0.3)
        yield
    w = env.gripper_width()
    ctx.info["grip_width"] = w
    if w < MISS_W:
        ctx.info["fail_reason"] = "miss"
        return False
    # no "blocked" check here (MuJoCo: opening > 15 mm after the close = a hidden rigid object; these scenes have none): the Isaac
    # finger drive (asset 400 N/m) leaves the gathered fold at 40-47 mm after 30 steps and squeezes it to ~7 mm during the lift.
    # The success criterion keeps the 15 mm limit
    return True


def cloth_lift(ctx):
    tgt = np.array([*ctx.grasp_xy, ctx.cfg.table_z + S.TIP_BELOW_TCP + LIFT_DZ])
    ok = yield from C.move(ctx, tgt, ctx.R_grasp, 1.0, speed=0.25, tol=0.01, max_steps=120)
    # the hand carrying the fold stalls ~1-2 cm short of the target (no integral action): the lift counts once above HAND_MIN_Z
    ok = ok or ctx.env.tcp()[0][2] > ctx.cfg.table_z + HAND_MIN_Z
    if not ok:
        ctx.info["fail_reason"] = "lift"
    return ok


S.SKILLS["cloth_pinch"] = [("approach", cloth_approach), ("descend", cloth_descend), ("close", cloth_close), ("lift", cloth_lift),
                           ("hold", S.hold)]

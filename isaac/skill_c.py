"""Edge-slide skill C (push -> align -> insert -> close -> lift -> hold) in Isaac Sim, oracle object state.

Port of thinobj/control/{primitives,fsm,arm}.py and the ThinLift scene (configs/oracle.yaml) from robosuite + MuJoCo.
Same scene geometry (table top z = 0.8, +y edge free at y = 0.3, Panda base at (0, 0.72, 0.22) facing -y), same object sampling
ranges, same primitives and success test (object bottom >= 4 cm above the table for 2 s). Control runs at 20 Hz like robosuite;
robosuite's OSC is replaced by damped least squares differential IK on the PhysX Jacobian, driving the joint position targets.

Must be imported after SimulationApp has started.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from isaacsim.core.api import World
from isaacsim.core.api.materials import PhysicsMaterial
from isaacsim.core.api.objects import DynamicCuboid, DynamicCylinder, FixedCuboid
from isaacsim.core.experimental.prims import Articulation, RigidPrim, XformPrim
from isaacsim.core.utils.stage import add_reference_to_stage
from isaacsim.storage.native import get_assets_root_path

# Hand frame orientations (columns = hand x, y, z in world). The Isaac panda_hand frame matches robosuite's Panda eef frame:
# z = approach, fingers close along y.
R_DOWN = np.stack([[0, -1, 0], [-1, 0, 0], [0, 0, -1]], axis=1).astype(float)   # hand down, fingers close along world x (push)
R_MID = np.stack([[-1, 0, 0], [0, 1, 0], [0, 0, -1]], axis=1).astype(float)     # hand down, fingers close along world y
R_PINCH = np.stack([[-1, 0, 0], [0, 0, -1], [0, -1, 0]], axis=1).astype(float)  # hand faces -y, fingers close vertically

TCP_OFFSET = 0.1034   # hand origin -> TCP along hand z (m); the finger tips end 9 mm further (measured: 0.1123)
FINGER_OPEN = 0.04


@dataclass
class Perturb:
    """thinobj/config.py PerturbCfg: deliberate execution errors for the failure dataset (defaults = no change)."""
    push_dx: float = 0.0
    push_dz: float = 0.0
    push_speed_scale: float = 1.0
    push_extra: float = 0.0
    pinch_dx: float = 0.0
    pinch_dy: float = 0.0
    pinch_dz: float = 0.0
    grip_cmd: float = 1.0           # Isaac: > 0 closes with grip_force * min(grip_cmd, 1) per finger; <= 0 stays open
    lift_speed: float = 1.0


@dataclass
class Cfg:
    # scene (configs/oracle.yaml + thinobj/config.py ThinCfg defaults)
    table_size: tuple = (0.8, 0.6)
    table_z: float = 0.8
    table_friction: float = 0.3
    robot_base: tuple = (0.0, 0.72, 0.22)
    robot_yaw_deg: float = -90.0
    home_q: tuple = (0.037, -0.316, 0.067, -1.36, 0.024, 1.074, 0.899)
    shape: str = "box"          # box | disk (set from the asset's category: Disk -> disk, else box)
    # FlatLab objects (HuggingFace Hwsss/FlatLab-Asset, CC-BY-4.0). The pool picks one per episode; "" = procedural box/disk.
    # As in the MuJoCo FlatLab runs (thinobj/env/thin_lift.py): rectangular assets scaled to a 0.054 m circumradius (keeps the
    # pusher start in reach) and the sampled thickness; disks to the sampled radius. Collision = convex hull of each FlatLab mesh.
    asset_root: str = "~/musa_work/assets/FlatLab"
    object_pool: tuple = ()
    flat_circumradius: float = 0.054
    friction_combine: str = "average"   # PhysX/Isaac Lab default; MuJoCo takes the larger friction of the pair ("max"). User decision 2026-12-12.
                                    # v1 of I2 (average): disks slid on after the push (overhang up to 38 mm), 63/100
    thickness_mm: float = 5.0
    box_half_xy: tuple = (0.030, 0.020)
    disk_radius: float = 0.030
    size_scale_range: tuple = (0.85, 1.15)
    mass_range: tuple = (0.005, 0.030)
    friction_range: tuple = (0.3, 0.8)
    x_range: tuple = (-0.08, 0.08)
    edge_dist_range: tuple = (0.03, 0.09)
    yaw_range_deg: tuple = (-180.0, 180.0)
    lift_height: float = 0.04
    hold_time_s: float = 2.0
    # control (thinobj/config.py ControlCfg defaults)
    control_hz: int = 20
    physics_hz: int = 240
    kp: float = 10.0            # position gain (1/s); twist = clip(kp * error, speed * v_max)
    v_max: float = 0.5          # m/s at speed = 1
    kr: float = 4.0             # orientation gain (1/s)
    w_max: float = 1.5          # rad/s
    pos_tol: float = 0.003
    rot_tol: float = 0.04
    ik_damping: float = 0.05
    k_null: float = 0.0         # null-space pull towards home_q (1/s); 0 = off
    integrate: bool = False     # integrated joint command (see ThinEdgeEnv.step)
    q_lead: float = 0.15        # integrate: max |commanded - measured| joint angle (rad)
    push_speed: float = 0.2
    push_step: float = 0.004    # m per control step (0.08 m/s)
    transit_dz: float = 0.04
    rot_dz: float = 0.15
    push_height: float = 0.0099
    push_tilt_deg: float = 15.0      # Isaac deviation (MuJoCo: 0). 2 mm disk, 25 seeds: 0 deg 12/25 ok, 8 launched by the rounded finger corner; 15 deg 23/25, 0 launched. Hand pitched about world x during the push; > 0: hand ahead of the finger tips (front face pushes down)
    obj_max_depen_vel: float = 0.0   # object PhysxRigidBodyAPI maxDepenetrationVelocity (m/s); 0 = PhysX default
    obj_pos_iters: int = 0           # object solver position iterations; 0 = PhysX default (Isaac Lab objects: 16)
    overhang_mode: str = "feedback"   # feedback: min(overhang_grip, centre-to-tip - overhang_max_com) (configs/final.yaml, grip_20) | fixed
    overhang_grip: float = 0.020
    overhang_target: float = 0.014     # fixed mode
    overhang_max_com: float = 0.002
    pad_tcp_offset: float = 0.009
    close_steps: int = 25
    lift_height_eef: float = 0.12
    hold_steps: int = 50
    perturb: Perturb = field(default_factory=Perturb)
    state_timeout: int = 150
    grip_force: float = 20.0    # N per finger (robosuite: kp 1000, capped at 20 N)
    finger_friction: float = 1.5     # Isaac deviation: no_recovery 40/50 -> 45/50 (boxes 15 -> 22/25). > 0: physics material on both finger links (robosuite pads: 1-2; Franka tips are rubber). 0 = none (PhysX default 0.5)
    finger_stiffness: float = 0.0   # N/m finger drive (0 = asset value 400). 2e4 tried: boxes 11/30, disks 0-4/15-25 (fingers stopped at 6 mm on a 2 mm disk); worse. Isaac Franka asset: 400 -> squeeze = 400 x (gap to closed): 0.4 N on a 2 mm,
                                    # 2 N on a 10 mm object; boxes slipped out (fail:hold). 2e4: the 20 N cap is reached at 1 mm. 0 = asset value
    safety: bool = True         # thinobj/control/safety.py: stop and retreat above these contact forces
    f_table_max: float = 40.0   # N, robot-table
    f_link_max: float = 80.0    # N, robot-anything except the object
    safety_persist: int = 2     # control steps a limit must be exceeded in a row. MuJoCo: 1. In PhysX the finger tips touching
                                # the table at the push start gave one-step spikes (42 N for one control step, then < 20 N)


# ------------------------------------------------------------------------------------------------ math
def quat_to_R(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def rotz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def rot_error(R_goal, R_cur):
    """Axis-angle vector of R_goal @ R_cur.T (world frame)."""
    Re = R_goal @ R_cur.T
    ang = np.arccos(np.clip((np.trace(Re) - 1) / 2, -1, 1))
    if ang < 1e-6:
        return np.zeros(3)
    v = np.array([Re[2, 1] - Re[1, 2], Re[0, 2] - Re[2, 0], Re[1, 0] - Re[0, 1]])
    if np.pi - ang < 1e-3:                          # near 180 deg: axis from the symmetric part
        A = (Re + np.eye(3)) / 2
        axis = A[:, int(np.argmax(np.diag(A)))]
        return ang * axis / np.linalg.norm(axis)
    return ang * v / (2 * np.sin(ang))


# ------------------------------------------------------------------------------------------------ object state
@dataclass
class ObjectState:
    """Same interface as thinobj/perception/state.py."""
    pos: np.ndarray
    yaw: float
    thickness: float
    size: tuple                 # box: (half_x, half_y); disk: (radius,)
    edge_y: float
    table_z: float
    shape: str = "box"
    extra: dict = field(default_factory=dict)

    def upper_y(self, x):
        if self.shape == "disk":
            r, dx = self.size[0], x - self.pos[0]
            return None if abs(dx) > r else float(self.pos[1] + np.sqrt(r * r - dx * dx))
        hx, hy = self.size
        c, s = np.cos(self.yaw), np.sin(self.yaw)
        pts = np.array([[sx * hx, sy * hy] for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
        pts = pts @ np.array([[c, s], [-s, c]]) + self.pos[:2]
        best = None
        for i in range(4):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % 4]
            if x0 == x1 or not (min(x0, x1) - 1e-12 <= x <= max(x0, x1) + 1e-12):
                continue
            y = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            best = y if best is None else max(best, y)
        return best

    def back_at(self, x):
        """Distance from the centre to the back face along the line at x (where a pusher at x makes contact)."""
        u = self.upper_y(2 * self.pos[0] - x)          # point symmetry: lower_y(x) = 2*cy - upper_y(2*cx - x)
        return self.back_extent() if u is None else float(u - self.pos[1])

    def back_extent(self):
        if self.shape == "disk":
            return float(self.size[0])
        hx, hy = self.size
        return float(hx * abs(np.sin(self.yaw)) + hy * abs(np.cos(self.yaw)))

    def best_pinch(self, half_window=0.006, n=200):
        ext = max(self.size) * 1.5
        xs = np.linspace(self.pos[0] - ext, self.pos[0] + ext, n)
        depth = np.full(n, -1.0)
        for i, x in enumerate(xs):
            vals = [self.upper_y(x + dx) for dx in np.linspace(-half_window, half_window, 5)]
            if all(v is not None for v in vals):
                depth[i] = min(vals) - self.edge_y
        i = int(np.argmax(depth))
        return float(xs[i]), float(depth[i])


# ------------------------------------------------------------------------------------------------ environment
class ThinEdgeEnv:
    def __init__(self, cfg: Cfg):
        self.cfg = c = cfg
        self.edge_y = c.table_size[1] / 2
        self.substeps = c.physics_hz // c.control_hz
        self.world = World(stage_units_in_meters=1.0, physics_dt=1.0 / c.physics_hz, rendering_dt=1.0 / c.control_hz)
        self.world.scene.add_default_ground_plane()
        tmat = PhysicsMaterial("/World/Materials/table", static_friction=c.table_friction, dynamic_friction=c.table_friction,
                               restitution=0.0)
        th = 0.05
        self.table = self.world.scene.add(FixedCuboid(
            prim_path="/World/Table", name="table", position=np.array([0, 0, c.table_z - th / 2]),
            scale=np.array([c.table_size[0], c.table_size[1], th]), size=1.0, color=np.array([0.35, 0.22, 0.13]),
            physics_material=tmat))
        add_reference_to_stage(get_assets_root_path() + "/Isaac/Robots/FrankaRobotics/FrankaPanda/franka.usd", "/World/Franka")
        yaw = np.deg2rad(c.robot_yaw_deg)
        XformPrim("/World/Franka").set_world_poses(positions=[list(c.robot_base)],
                                                  orientations=[[np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]])
        self.base_xy = np.array(c.robot_base[:2])
        if c.finger_friction > 0:
            import omni.usd
            from pxr import UsdShade
            fmat = PhysicsMaterial("/World/Materials/finger", static_friction=c.finger_friction,
                                   dynamic_friction=c.finger_friction, restitution=0.0)
            stage = omni.usd.get_context().get_stage()
            m = UsdShade.Material(stage.GetPrimAtPath(fmat.prim_path))
            for f in ("panda_leftfinger", "panda_rightfinger"):    # on the link (colliders below are instance proxies);
                prim = stage.GetPrimAtPath(f"/World/Franka/{f}")      # strongerThanDescendants: the binding resolves down to them
                assert prim.IsValid(), f
                UsdShade.MaterialBindingAPI.Apply(prim).Bind(m, UsdShade.Tokens.strongerThanDescendants, "physics")
        self.obj = None
        self.contacts = None
        self.render = False
        self.rng = np.random.default_rng(0)
        self.dt = 1.0 / c.control_hz

    # ---------------------------------------------------------------- reset
    def reset(self, seed):
        c = self.cfg
        self.rng = rng = np.random.default_rng(seed)
        t = c.thickness_mm * 1e-3
        k = rng.uniform(*c.size_scale_range)
        asset = c.object_pool[int(rng.integers(len(c.object_pool)))] if c.object_pool else ""
        if asset:
            c.shape = "disk" if asset.split("/")[0] == "Disk" else "box"
            aspect = self._asset_xy(asset)
            hx, hy = np.asarray(aspect) / np.hypot(*aspect) * c.flat_circumradius * k
        else:
            hx, hy = np.array(c.box_half_xy) * k
        r = c.disk_radius * k
        mass = rng.uniform(*c.mass_range)
        mu = rng.uniform(*c.friction_range)
        d0, d1 = c.edge_dist_range
        if asset and c.shape == "box":       # whole object on the table; pusher start in reach (thin_lift.py, flatlab style)
            rad = float(np.hypot(hx, hy))
            d0 = max(d0, rad + 0.005)
            d1 = max(d0, min(d0 + 0.02, self.edge_y - 0.17 - rad))
        d = rng.uniform(d0, d1)
        x = rng.uniform(*c.x_range)
        yaw = rng.uniform(*np.deg2rad(c.yaw_range_deg))
        size = (float(hx), float(hy)) if c.shape == "box" else (float(r),)
        self.obj_info = dict(asset=asset, shape=c.shape, thickness=t, half=size, mass=float(mass), friction=float(mu), edge_dist=float(d),
                             x=float(x), yaw=float(yaw))
        if self.obj is not None:
            self.world.stop()                       # physics views must not be live while the object is rebuilt
            if self.world.scene.object_exists("thin"):            # procedural box/disk (scene object)
                self.world.scene.remove_object("thin")
            else:                                                   # FlatLab asset (plain USD prims)
                import omni.usd
                omni.usd.get_context().get_stage().RemovePrim("/World/Thin")
        omat = PhysicsMaterial(f"/World/Materials/obj_{seed}", static_friction=mu, dynamic_friction=mu, restitution=0.0)
        self._combine(omat.prim_path)
        pose = dict(prim_path="/World/Thin", name="thin", position=np.array([x, self.edge_y - d, c.table_z + t / 2 + 0.0005]),
                    orientation=np.array([np.cos(yaw / 2), 0, 0, np.sin(yaw / 2)]), mass=mass, physics_material=omat)
        if asset:
            self.obj = self._add_flatlab(asset, pose, 2 * hx if c.shape == "box" else 2 * r,
                                         2 * hy if c.shape == "box" else 2 * r, t, omat)
        elif c.shape == "box":
            self.obj = self.world.scene.add(DynamicCuboid(scale=np.array([2 * hx, 2 * hy, t]), size=1.0,
                                                          color=np.array([0.9, 0.2, 0.2]), **pose))
        else:
            self.obj = self.world.scene.add(DynamicCylinder(radius=r, height=t, color=np.array([0.2, 0.4, 0.9]), **pose))
        if not asset:
            self._set_contact_offsets("/World/Thin", 0.002, 0.0)
        if c.safety and self.contacts is None:      # contact sensors must exist before the simulation starts
            from isaacsim.core.prims import RigidPrim as LegacyRigidPrim
            self.contacts = LegacyRigidPrim("/World/Franka/panda_(link[1-7]|hand|leftfinger|rightfinger)", name="robot_contacts",
                                            contact_filter_prim_paths_expr=["/World/Table", "/World/Thin"], max_contact_count=256)
            self.world.scene.add(self.contacts)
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
            kd[0, 7:] = 2 * np.sqrt(c.finger_stiffness * 0.02)          # ~critical for a ~20 g finger
            self.robot.set_dof_gains(kp, kd)
        q = np.zeros((1, n))
        q[0, :7] = c.home_q
        q[0, 7:] = FINGER_OPEN
        self.robot.set_dof_positions(q)
        self.robot.set_dof_position_targets(q)
        self.q_cmd = q[0].copy()
        self.hand_index = self.robot.link_names.index("panda_hand")
        self.air = 0
        self.steps = 0
        self.safety_reason, self.f_table_peak, self.f_other_peak = "", 0.0, 0.0
        self._viol, self.f_spikes = 0, 0
        self.hold_needed = int(round(c.hold_time_s * c.control_hz))
        for _ in range(10):                                   # settle the object
            self._physics(self.substeps)
        return self

    def _asset_path(self, asset):
        import os
        cat, name = asset.split("/")
        if cat == "SR":                                  # NVIDIA SimReady asset (isaac/sr_assets.py)
            from sr_assets import sr_path
            return sr_path(name)
        return os.path.join(os.path.expanduser(self.cfg.asset_root), cat, f"{name}.usd")

    def _asset_xy(self, asset):
        """(size x, size y) of the asset's bounding box (any unit: only the aspect ratio is used)."""
        from pxr import Usd, UsdGeom
        st = Usd.Stage.Open(self._asset_path(asset))
        r = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"]).ComputeWorldBound(st.GetPseudoRoot()).ComputeAlignedRange()
        sz = r.GetMax() - r.GetMin()
        return float(sz[0]), float(sz[1])

    def _add_flatlab(self, asset, pose, sx, sy, sz, omat, approx="convexHull"):
        """FlatLab USD referenced under /World/Thin/fit/asset; `fit` scales and centres it to (sx, sy, sz) metres, so the body origin
        (/World/Thin) is the geometric centre. Adds rigid body, mass, convex hull collision per mesh and the friction material."""
        import omni.usd
        from pxr import Gf, PhysxSchema, Usd, UsdGeom, UsdPhysics, UsdShade
        stage = omni.usd.get_context().get_stage()
        body = UsdGeom.Xform.Define(stage, "/World/Thin")
        fit = UsdGeom.Xform.Define(stage, "/World/Thin/fit")
        ap = stage.DefinePrim("/World/Thin/fit/asset")
        ap.GetReferences().AddReference(self._asset_path(asset))
        if asset.startswith("SR/"):                      # SimReady: the asset's own rigid bodies / joints off (isaac/sr_assets.py)
            from sr_assets import neutralise
            neutralise(stage, "/World/Thin/fit/asset")
        cache = UsdGeom.BBoxCache(Usd.TimeCode.Default(), ["default", "render"])
        rng_ = cache.ComputeRelativeBound(ap, fit.GetPrim()).ComputeAlignedRange()
        lo, hi = np.array(rng_.GetMin()), np.array(rng_.GetMax())
        scale = np.array([sx, sy, sz]) / np.maximum(hi - lo, 1e-9)
        center = (lo + hi) / 2
        fit.AddTranslateOp().Set(Gf.Vec3d(*(-scale * center)))
        fit.AddScaleOp().Set(Gf.Vec3f(*scale))
        x, y, z = pose["position"]
        w, qx, qy, qz = pose["orientation"]
        body.AddTranslateOp().Set(Gf.Vec3d(float(x), float(y), float(z)))
        body.AddOrientOp().Set(Gf.Quatf(float(w), float(qx), float(qy), float(qz)))
        UsdPhysics.RigidBodyAPI.Apply(body.GetPrim())
        UsdPhysics.MassAPI.Apply(body.GetPrim()).CreateMassAttr(float(pose["mass"]))
        c = self.cfg
        if c.obj_max_depen_vel > 0 or c.obj_pos_iters > 0:
            rb = PhysxSchema.PhysxRigidBodyAPI.Apply(body.GetPrim())
            if c.obj_max_depen_vel > 0:
                rb.CreateMaxDepenetrationVelocityAttr(float(c.obj_max_depen_vel))
            if c.obj_pos_iters > 0:
                rb.CreateSolverPositionIterationCountAttr(int(c.obj_pos_iters))
        mat = UsdShade.Material(stage.GetPrimAtPath(omat.prim_path))
        n = 0
        for p in Usd.PrimRange(ap):
            if p.GetTypeName() != "Mesh":
                continue
            UsdPhysics.CollisionAPI.Apply(p)
            UsdPhysics.MeshCollisionAPI.Apply(p).CreateApproximationAttr(approx)    # plates: convexDecomposition (concave)
            api = PhysxSchema.PhysxCollisionAPI.Apply(p)
            api.CreateContactOffsetAttr(0.002)
            api.CreateRestOffsetAttr(0.0)
            UsdShade.MaterialBindingAPI.Apply(p).Bind(mat, UsdShade.Tokens.weakerThanDescendants, "physics")
            n += 1
        assert n > 0, f"{asset}: no mesh"
        self.obj_info["fit_scale"] = [float(v) for v in scale]
        return body

    def _combine(self, path):
        """Friction combine mode of a material; PhysX uses the highest-priority mode of the pair (max beats average)."""
        if self.cfg.friction_combine == "average":
            return
        import omni.usd
        from pxr import PhysxSchema
        prim = omni.usd.get_context().get_stage().GetPrimAtPath(path)
        PhysxSchema.PhysxMaterialAPI.Apply(prim).CreateFrictionCombineModeAttr(self.cfg.friction_combine)

    @staticmethod
    def _set_contact_offsets(path, contact, rest):
        from pxr import PhysxSchema
        import omni.usd
        prim = omni.usd.get_context().get_stage().GetPrimAtPath(path)
        api = PhysxSchema.PhysxCollisionAPI.Apply(prim)
        api.CreateContactOffsetAttr(contact)
        api.CreateRestOffsetAttr(rest)

    def _physics(self, n):
        for _ in range(n):
            self.world.step(render=False)
        if self.render:
            # render once per control step when recording. Not world.step(render=True): it also advances physics by a whole
            # rendering_dt (measured +0.0458 s instead of 1/240 s), so recorded episodes differed from the unrecorded runs
            self.world.render()

    # ---------------------------------------------------------------- observation
    def tcp(self):
        p, q = (a.numpy()[0] for a in self.hand.get_world_poses())
        R = quat_to_R(q)
        return p + R[:, 2] * TCP_OFFSET, R, p

    def gripper_width(self):
        q = self.robot.get_dof_positions().numpy()[0]
        return float(q[7] + q[8])

    def object_state(self) -> ObjectState:
        p, q = (a.numpy()[0] for a in self.objp.get_world_poses())
        R = quat_to_R(q)
        info = self.obj_info
        return ObjectState(pos=p.astype(float), yaw=float(np.arctan2(R[1, 0], R[0, 0])), thickness=info["thickness"],
                           size=info["half"], edge_y=self.edge_y, table_z=self.cfg.table_z, shape=info["shape"])

    def object_height(self):
        p = self.objp.get_world_poses()[0].numpy()[0]
        return float(p[2] - self.obj_info["thickness"] / 2 - self.cfg.table_z)

    def success(self):
        return self.air >= self.hold_needed

    # ---------------------------------------------------------------- control
    def step(self, pos, R, grip, speed=1.0):
        """One 20 Hz control step towards TCP pose (pos, R); grip > 0 closes. Returns (|ep|, |er|) before the step."""
        c = self.cfg
        tcp, Rc, hand_p = self.tcp()
        ep = np.asarray(pos) - tcp
        er = rot_error(R, Rc)
        # the equivalent robosuite OSC action of thinobj/control/arm.py (kp 10, kr 3, rot_speed 0.25, base frame): an input of
        # the learned monitor (I4). Not used for control here
        Rb_T = rotz(np.deg2rad(c.robot_yaw_deg)).T
        self.last_act = np.concatenate([Rb_T @ np.clip(10.0 * ep, -speed, speed),
                                        Rb_T @ np.clip(3.0 * er, -0.25, 0.25), [float(grip)]])
        v = c.kp * ep
        nv = np.linalg.norm(v)
        vmax = speed * c.v_max
        if nv > vmax:
            v *= vmax / nv
        w = c.kr * er
        nw = np.linalg.norm(w)
        if nw > c.w_max:
            w *= c.w_max / nw
        J = self.robot.get_jacobian_matrices().numpy()[0, self.hand_index - 1][:, :7]     # hand origin, world frame
        r = tcp - hand_p
        Jv = J[:3] + np.cross(J[3:].T, r).T                 # v_tcp = v_hand + w x r, per joint column
        Jt = np.vstack([Jv, J[3:]])
        lam = c.ik_damping
        Jpinv = Jt.T @ np.linalg.inv(Jt @ Jt.T + lam * lam * np.eye(6))
        dq = Jpinv @ np.concatenate([v, w])
        q = self.robot.get_dof_positions().numpy()
        if c.k_null > 0:                         # optional pull of the redundant motion towards the home posture (off by default:
            dq += (np.eye(7) - Jpinv @ Jt) @ (c.k_null * (np.asarray(c.home_q) - q[0, :7]))   # it broke the reorientation in align)
        tgt = q.copy()
        if c.integrate:
            # integrated joint command (integral action, no gravity sag), kept within q_lead of the measured joints.
            # Tried on 5 mm, 30 seeds: 5/30 (faster tracking overshot the push to 17-24 mm and broke insert/close); off by default.
            self.q_cmd[:7] = np.clip(self.q_cmd[:7] + dq * self.dt, q[0, :7] - c.q_lead, q[0, :7] + c.q_lead)
            tgt[0, :7] = self.q_cmd[:7]
        else:
            # offset from the measured joints (no integral action: the hand sags 1-4 mm under gravity; tolerances allow for it)
            tgt[0, :7] += dq * self.dt
        tgt[0, 7:] = 0.0 if grip > 0 else getattr(self, "open_target", FINGER_OPEN)     # partial opening: rim lift (skills_ab.py)
        eff = c.grip_force * float(np.clip(grip, 0.05, 1.0)) if grip > 0 else c.grip_force
        if eff != getattr(self, "_grip_eff", c.grip_force):
            mx = self.robot.get_dof_max_efforts().numpy().copy()
            mx[0, 7:] = eff
            self.robot.set_dof_max_efforts(mx)
        self._grip_eff = eff
        self.robot.set_dof_position_targets(tgt)
        self._physics(self.substeps)
        self.steps += 1
        self.air = self.air + 1 if self.object_height() > c.lift_height else 0
        if c.safety:
            self._check_safety()
        return float(np.linalg.norm(ep)), float(np.linalg.norm(er))

    def contact_forces(self):
        """(robot-table, largest robot-other) contact force magnitudes (N); other = not table, not the object."""
        m = self.contacts.get_contact_force_matrix(dt=1.0 / self.cfg.physics_hz)       # (links, [table, object], 3)
        net = self.contacts.get_net_contact_forces(dt=1.0 / self.cfg.physics_hz)        # (links, 3)
        if m is None or net is None:
            return 0.0, 0.0
        m, net = np.asarray(m), np.asarray(net)
        # normal component only, as thinobj/control/safety.py (mj_contactForce f[0]); the table top normal is +z. The full
        # vector also counted the pusher's sliding friction (20-27 N during every push) and an impact spike on touch-down
        # (42 N: safety stop in the I4 smoke test)
        f_table = float(np.abs(m[:, 0, 2]).sum())
        f_other = float(np.linalg.norm(net - m[:, 0] - m[:, 1], axis=-1).max())
        return f_table, f_other

    def _check_safety(self):
        f_table, f_other = self.contact_forces()
        self.f_table_peak, self.f_other_peak = max(self.f_table_peak, f_table), max(self.f_other_peak, f_other)
        why = ("robot_table_force" if f_table > self.cfg.f_table_max else
               "robot_contact_force" if f_other > self.cfg.f_link_max else "")
        self._viol = self._viol + 1 if why else 0
        if why:
            self.f_spikes = getattr(self, "f_spikes", 0) + (self._viol == 1)
        if not self.safety_reason and why and self._viol >= self.cfg.safety_persist:
            self.safety_reason = why

    def yawed(self, R, target_xy):
        d = np.asarray(target_xy, float) - self.base_xy
        psi = np.arctan2(d[0], -d[1])
        return rotz(psi) @ R


# ------------------------------------------------------------------------------------------------ primitives (generators)
# Each yields once per control step (the step is executed inside) and returns True/False.
class Ctx:
    def __init__(self, env: ThinEdgeEnv):
        self.env, self.cfg, self.info = env, env.cfg, {}
        self.R_pinch = None

    def state(self):
        return self.env.object_state()


def move(ctx, pos, R, grip, speed=1.0, tol=None, max_steps=200):
    c = ctx.cfg
    for _ in range(max_steps):
        p = pos() if callable(pos) else pos
        en, rn = ctx.env.step(p, R, grip, speed)
        if en < (tol or c.pos_tol) and rn < c.rot_tol:
            return True
        yield
    return False


def cur_R(ctx):
    return ctx.env.tcp()[1]


def move_safe(ctx, pos, R, grip, speed=1.0, tol=None):
    c = ctx.cfg
    cur = ctx.env.tcp()[0]
    top = c.table_z + c.transit_dz
    ok = yield from move(ctx, np.array([cur[0], cur[1], top]), cur_R(ctx), grip, speed, tol=0.01)
    ok = ok and (yield from move(ctx, np.array([pos[0], pos[1], top]), R, grip, speed, tol=0.01))
    # line up 1 cm above the goal first: correcting the last ~1-2 cm sideways while the finger tips already touch the table
    # stalled on table friction (the hand sags under gravity, tip 0.3 mm into the table, 1.8 cm off in x: fail:push_unreachable
    # on 6/30 seeds). tol 6 mm: the hand sags up to ~4 mm (no integral action), a 3 mm tolerance was never met
    ok = ok and (yield from move(ctx, np.asarray(pos) + [0, 0, 0.01], R, grip, min(speed, 0.4), tol=0.006))
    return ok and (yield from move(ctx, np.asarray(pos), R, grip, min(speed, 0.4), tol))


def slide(ctx):
    c = ctx.cfg
    s = ctx.state()
    x0 = s.pos[0]
    z = s.table_z + c.push_height
    start = np.array([x0, s.pos[1] - s.back_extent() - 0.020, z])
    ok = yield from move_safe(ctx, start, R_DOWN, 1.0, tol=0.006)
    if not ok:
        ctx.info["fail_reason"] = "push_unreachable"
        return False
    y_cmd = ctx.env.tcp()[0][1]
    goal = (min(c.overhang_grip, s.back_extent() - c.overhang_max_com) if c.overhang_mode == "feedback"
            else c.overhang_target)
    ctx.info["overhang_goal"] = goal
    for _ in range(300):
        s = ctx.state()
        xs, depth = s.best_pinch()
        ctx.info.update(overhang=depth, pinch_x=xs)
        if depth >= goal:
            return True
        if s.pos[1] > s.edge_y - c.overhang_max_com:
            ctx.info["fail_reason"] = "com_past_edge"
            return False
        if ctx.env.tcp()[0][1] > s.pos[1] + 0.02:
            ctx.info["fail_reason"] = "pusher_passed_object"
            return False
        y_cmd += c.push_step
        ctx.env.step(np.array([x0, y_cmd, z]), R_DOWN, 1.0, speed=c.push_speed)
        ctx.info["push_steps"] = ctx.info.get("push_steps", 0) + 1
        yield
    ctx.info["fail_reason"] = "push_timeout"
    return False


def align(ctx):
    c = ctx.cfg
    s = ctx.state()
    xs, _ = s.best_pinch()
    pt = c.perturb
    xs += pt.pinch_dx
    zc = s.table_z + s.thickness / 2 + pt.pinch_dz
    transit = s.table_z + c.transit_dz
    top = s.table_z + c.rot_dz
    cur = ctx.env.tcp()[0]
    out = np.array([xs, s.edge_y + 0.10, transit])
    rot_pos = np.array([xs, s.edge_y + 0.10, top])
    Rmid = ctx.env.yawed(R_MID, rot_pos[:2])
    ctx.R_pinch = Rpinch = ctx.env.yawed(R_PINCH, [xs, s.edge_y + 0.01])
    ok = yield from move(ctx, np.array([cur[0], cur[1], transit]), cur_R(ctx), 1.0, tol=0.01)
    ok = ok and (yield from move(ctx, out, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from move(ctx, rot_pos, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from move(ctx, rot_pos, Rmid, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from move(ctx, rot_pos, Rpinch, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from move(ctx, np.array([xs, s.edge_y + 0.07, zc]), Rpinch, -1.0, tol=0.004, max_steps=300))
    if not ok:
        ctx.info["fail_reason"] = "align_unreachable"
    return ok


def insert(ctx):
    c = ctx.cfg
    s = ctx.state()
    xs, _ = s.best_pinch()
    pt = c.perturb
    xs += pt.pinch_dx
    zc = s.table_z + s.thickness / 2 + pt.pinch_dz
    target = np.array([xs, s.edge_y + c.pad_tcp_offset + pt.pinch_dy, zc])
    ok = yield from move(ctx, target, ctx.R_pinch, -1.0, speed=0.5, tol=0.006, max_steps=120)
    ctx.info["insert_ok"] = ok
    return ok


def close(ctx):
    c = ctx.cfg
    s0 = ctx.state()
    pos = ctx.env.tcp()[0].copy()
    for _ in range(c.close_steps):
        ctx.env.step(pos, ctx.R_pinch, c.perturb.grip_cmd)
        yield
    w = ctx.env.gripper_width()
    ctx.info["grip_width"] = w
    return w > 0.5 * s0.thickness


def lift(ctx):
    c = ctx.cfg
    cur = ctx.env.tcp()[0].copy()
    out = cur + np.array([0, 0.02, 0])
    g, ls = c.perturb.grip_cmd, c.perturb.lift_speed
    yield from move(ctx, out, ctx.R_pinch, g, speed=min(0.3 * ls, 1.0), tol=0.006, max_steps=60)
    top = out + np.array([0, 0, c.lift_height_eef])
    return (yield from move(ctx, top, ctx.R_pinch, g, speed=min(0.5 * ls, 1.0), tol=0.01, max_steps=120))


def hold_grasp(ctx):
    c = ctx.cfg
    pos = ctx.env.tcp()[0].copy()
    for _ in range(c.hold_steps):
        if ctx.env.success():
            return True
        ctx.env.step(pos, ctx.R_pinch, c.perturb.grip_cmd)
        yield
    return ctx.env.success()


def retreat(ctx):
    """Safety: open the gripper and move 10 cm up."""
    cur = ctx.env.tcp()[0]
    yield from move(ctx, cur + [0, 0, 0.10], cur_R(ctx), -1.0, speed=0.5, tol=0.01, max_steps=40)
    return True


SKILL_C = [("push", slide), ("align", align), ("insert", insert), ("close", close), ("lift", lift), ("hold", hold_grasp)]


def run_episode(env: ThinEdgeEnv, seed: int, max_steps: int = 1500, on_step=None):
    """Runs skill C once. Returns dict(success, result, steps, ...)."""
    env.reset(seed)
    ctx = Ctx(env)
    result = "success"
    for name, prim in SKILL_C:
        gen = prim(ctx)
        n = 0
        try:
            while True:
                next(gen)
                n += 1
                if env.safety_reason:
                    result = f"safety:{env.safety_reason}"
                    env.cfg.safety = False                 # no re-trigger while retreating
                    try:
                        for _ in retreat(ctx):
                            pass
                    finally:
                        env.cfg.safety = True
                    break
                if on_step:
                    on_step(env)
                if n > ctx.cfg.state_timeout * 3:
                    result = f"fail:{name}_timeout"
                    break
                if env.steps >= max_steps:
                    result = f"fail:{name}_max_steps"
                    break
        except StopIteration as e:
            if not e.value:
                result = f"fail:{ctx.info.pop('fail_reason', name)}"
        if result != "success":
            break
    ok = bool(env.success())
    if result == "success" and not ok:
        result = "fail:hold"
    return dict(success=ok, result=result, steps=env.steps, seed=seed, f_table_peak=env.f_table_peak,
                f_other_peak=env.f_other_peak, **env.obj_info,
                **{k: v for k, v in ctx.info.items() if isinstance(v, (int, float, str, bool))})

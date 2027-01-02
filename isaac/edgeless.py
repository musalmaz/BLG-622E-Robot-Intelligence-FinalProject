"""Scenes in which the push over the table's near edge is not possible or not directly possible (docs/isaac_kenarsiz_notlar.md). The flat objects, seeds and
physics of the scene "flat" (skills_ab.SkillEnv); only the surroundings change:
  wall    a wall along the near edge, where skill L pushes the object over; the other edges are free. Placements as in the open scene
  closed  walls along the near edge and both sides; only the far edge, behind the object, is free. Placements as in the open scene
  far     no wall, the object 20-24 cm (open scene: 3-9 cm) from the near edge, the nearest one
  tray    the object lies in a serving tray (SimReady, 35 x 23 x 3 cm, fixed), 18 cm from the near edge: a rim on all sides
Neither system is told. Import after SimulationApp has started."""
import numpy as np
import omni.usd
from isaacsim.core.api.materials import PhysicsMaterial
from isaacsim.core.api.objects import FixedCuboid
from pxr import Gf, Usd, UsdGeom, UsdPhysics, UsdShade

SCENES = ("wall", "closed", "far", "tray")
WALL_H, WALL_T = 0.06, 0.015
TRAY, TRAY_FLOOR, TRAY_Y = "utensil_servingTray_plastic_a01", 0.002, 0.12          # 35.5 x 23.5 x 3 cm, sloping rim; centre 18 cm from the near edge


class EdgelessMixin:
    kind = ""
    tray_floor = tray_rim = 0.0
    max_height = -1.0

    def __init__(self, cfg, *a):
        if self.kind == "far":
            cfg.edge_dist_range = (0.20, 0.24)
        elif self.kind == "tray":
            cfg.edge_dist_range = (0.30 - TRAY_Y, 0.30 - TRAY_Y)
        super().__init__(cfg, *a)
        hx, hy, z = cfg.table_size[0] / 2, cfg.table_size[1] / 2, cfg.table_z
        mat = PhysicsMaterial("/World/Materials/fixture", static_friction=cfg.table_friction, dynamic_friction=cfg.table_friction, restitution=0.0)
        low = 0.05                                       # the walls stand beside the table top and start at its lower side
        size = lambda sx, sy: np.array([sx, sy, WALL_H + low])
        walls = {"near": ((0, hy + WALL_T / 2), size(2 * hx + 2 * WALL_T, WALL_T))}
        for n, s in (("left", -1), ("right", 1)):
            walls[n] = ((s * (hx + WALL_T / 2), 0), size(WALL_T, 2 * hy))
        for n in {"wall": ("near",), "closed": ("near", "left", "right")}.get(self.kind, ()):
            (x, y), sz = walls[n]
            self.world.scene.add(FixedCuboid(prim_path=f"/World/Wall_{n}", name=f"wall_{n}", position=np.array([x, y, z + (WALL_H - low) / 2]), scale=sz, size=1.0,
                                             color=np.array([0.55, 0.55, 0.52]), physics_material=mat))
        if self.kind == "tray":
            self._add_tray(mat)

    def _add_tray(self, mat):
        from sr_assets import mesh_points, neutralise, sr_path
        stage = omni.usd.get_context().get_stage()
        fit = UsdGeom.Xform.Define(stage, "/World/Tray")
        ap = stage.DefinePrim("/World/Tray/asset")
        ap.GetReferences().AddReference(sr_path(TRAY))
        neutralise(stage, "/World/Tray/asset")
        P = mesh_points(TRAY)
        lo, hi = P.min(0), P.max(0)
        c = (lo + hi) / 2
        # turned by 90 deg: the long side along the table's near edge; (x, y) -> (-y, x)
        fit.AddTranslateOp().Set(Gf.Vec3d(float(c[1]), float(TRAY_Y - c[0]), float(self.cfg.table_z - lo[2])))
        fit.AddRotateZOp().Set(90.0)
        m = UsdShade.Material(stage.GetPrimAtPath(mat.prim_path))
        for p in Usd.PrimRange(ap):
            if p.IsA(UsdGeom.Mesh):
                UsdPhysics.CollisionAPI.Apply(p)
                UsdPhysics.MeshCollisionAPI.Apply(p).CreateApproximationAttr("none")          # static: the exact mesh
                UsdShade.MaterialBindingAPI.Apply(p).Bind(m, UsdShade.Tokens.strongerThanDescendants, "physics")
        self.tray_floor, self.tray_rim = TRAY_FLOOR, float(hi[2] - lo[2])

    def _add_flatlab(self, asset, pose, *a, **k):
        pose["position"] = pose["position"] + np.array([0, 0, self.tray_floor])
        return super()._add_flatlab(asset, pose, *a, **k)

    def reset(self, *a, **k):
        self.max_height = -1.0
        return super().reset(*a, **k)

    def _score(self):
        super()._score()
        self.max_height = max(self.max_height, self.object_height())

    def lift_line(self):
        """Lowest point of the object above this (m over the table): picked up. Tray: above its rim, as the pen above the mug's"""
        return self.tray_rim if self.kind == "tray" else 0.01


def make(Env, kind, *mixins):
    return type(f"{Env.__name__}_{kind}", (*mixins, EdgelessMixin, Env), dict(kind=kind))

"""FlatLab's evaluation protocol (arXiv 2608.14049; code read 2026-12-27, nothing copied) for its deformable objects in our cell: 5 trials per
object, the object at FlatLab's size (its asset x 0.8), the long side along the table, yaw within +-10 deg.
Ours: PhysX surface deformables (theirs: particle cloth), one arm (theirs: two), table 0.8 x 0.6 m, robot, cameras, skills. The robot base stands at
0.52 m as in the pen scene (FlatLab: 0.53). The whole object lies on the table where it fits, 1-3 cm inside the robot's edge, else centred.
Success, FlatLab's: the object's highest point is above the lowest point of the raised hand; here for 2 s, with the hand 8 cm above the table. Our own cloth
criterion (30 % of the cloth lifted, opening < 15 mm) is logged too: info own_hold, lifted_frac.
Import after SimulationApp has started."""
import numpy as np

import skill_cloth as SC
from skill_pen import HIGH_BASE

SCALE, YAW = 0.8, np.deg2rad(10.0)
AREA_MASS = (0.01 / 0.18 ** 2, 0.03 / 0.18 ** 2)      # kg / m2: the areal mass of ClothEnv's cloths
GRID = 0.0125                                         # m, largest vertex distance of the sheets
BENCH_OBJECTS = tuple(f"{c}/{c}{i}" for c, k in (("Scarf", (2, 3, 4)), ("Shorts", (1, 2, 3, 4)), ("Skirt", (1, 2, 3, 4)), ("Towel", (1, 2, 3, 4)))
                      for i in k)                     # FlatLab objects in none of our tests or training runs


class BenchEnv(SC.ClothEnv):
    def __init__(self, cfg):
        cfg.robot_base = HIGH_BASE
        super().__init__(cfg)
        self._sheets = {}

    def _sheet(self, asset):
        if asset in self._sheets:
            return self._sheets[asset]
        from pxr import Usd, UsdGeom, UsdShade
        st = Usd.Stage.Open(self._asset_path(asset))                   # kept: a prim dies with its stage
        prim = [p for p in st.Traverse() if p.IsA(UsdGeom.Mesh)][0]
        m, pv = UsdGeom.Mesh(prim), UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
        M = np.array(UsdGeom.Xformable(prim).ComputeLocalToWorldTransform(0))
        P = (np.array(m.GetPointsAttr().Get(), float) @ M[:3, :3] + M[3, :3]) * SCALE
        idx, counts = np.array(m.GetFaceVertexIndicesAttr().Get()), np.array(m.GetFaceVertexCountsAttr().Get())
        uv = np.array(pv.Get(), float)
        if pv.IsIndexed():
            uv = uv[np.array(pv.GetIndices())]
        lo, hi = P.min(0), P.max(0)
        mat = UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0]              # also one bound further up (Skirt3)
        d = dict(size=(hi - lo)[:2], mat=str(mat.GetPath()) if mat else None)
        if asset.split("/")[0] in ("Shorts", "Skirt"):                 # garments: both layers, FlatLab's own mesh
            d.update(V=P - [*((lo + hi) / 2)[:2], lo[2]], faces=idx.tolist(), counts=counts.tolist(), uv=uv, interp=pv.GetInterpolation())
        else:                                                          # scarves, fabrics, towels (closed slabs): one rectangular sheet
            from scipy.interpolate import griddata
            vuv = np.zeros((len(P), 2))
            top = np.repeat(np.add.reduceat(P[idx, 2], np.r_[0, np.cumsum(counts)[:-1]]) / counts, counts) >= (lo[2] + hi[2]) / 2 - 1e-9
            sel = idx[top]
            vuv[sel] = uv[top] if len(uv) == len(idx) else uv[sel]
            sel = np.unique(sel)
            nx, ny = (int(np.ceil(v / GRID)) + 1 for v in d["size"])
            gx, gy = np.meshgrid(np.linspace(lo[0], hi[0], nx), np.linspace(lo[1], hi[1], ny))
            g = np.c_[gx.ravel(), gy.ravel()]
            faces = SC.grid_faces(ny, nx)
            d.update(V=np.c_[g - ((lo + hi) / 2)[:2], np.zeros(len(g))], faces=faces, counts=[4] * (len(faces) // 4),
                     uv=griddata(P[sel, :2], vuv[sel], g, method="nearest"))
        self._sheets[asset] = d
        return d

    def _cloth(self, asset, rng):
        d = self._sheet(asset)
        yaw = rng.uniform(-YAW, YAW)
        w, h = d["size"]
        deep = (w * abs(np.sin(yaw)) + h * np.cos(yaw)) / 2
        y = max(self.edge_y - deep - rng.uniform(0.01, 0.03), 0.0)
        self.own_air = self.own_hold = 0
        return dict(d, x=rng.uniform(-0.02, 0.02), y=y, yaw=yaw, mass=w * h * rng.uniform(*AREA_MASS))

    def object_height(self):
        if self.cloth_mesh is None:
            return 0.0
        W, tip = self.cloth_points(), self.tcp()[0][2] - SC.S.TIP_BELOW_TCP
        up = self.tcp()[0][2] > self.cfg.table_z + SC.HAND_MIN_Z
        frac = self.lifted_fraction(W)
        self.own_air = self.own_air + 1 if up and frac >= SC.LIFT_FRAC and self.gripper_width() < SC.BLOCKED_W else 0
        self.own_hold = max(self.own_hold, self.own_air)
        self.obj_info.update(lifted_frac=frac, own_hold=self.own_hold >= getattr(self, "hold_needed", 40), top_over_tip=float(W[:, 2].max() - tip))
        return 1.0 if up and tip > self.cfg.table_z + 0.05 and W[:, 2].max() > tip else 0.0

"""Algi arayuzu: tum algi modlari (oracle / gurultulu derinlik / stereo) ayni ObjectState'i uretir."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from robosuite.utils import transform_utils as T


@dataclass
class ObjectState:
    pos: np.ndarray                 # merkez (dunya, m)
    yaw: float                      # z ekseni etrafinda donus (rad)
    thickness: float                # m
    shape: str                      # box | disk
    size: tuple                     # box: (yari_x, yari_y); disk: (yaricap,)
    edge_y: float                   # masa +y kenarinin dunya y koordinati
    table_z: float                  # masa ustu z
    sigma_thickness: float = 0.0    # belirsizlik (oracle'da 0)
    extra: dict = field(default_factory=dict)

    @property
    def edge_distance(self) -> float:
        return float(self.edge_y - self.pos[1])

    def upper_y(self, x: float) -> float | None:
        """Ayak izinin x'teki en buyuk y'si (yoksa None)."""
        cx, cy = self.pos[0], self.pos[1]
        if self.shape == "disk":
            r = self.size[0]
            dx = x - cx
            return None if abs(dx) > r else float(cy + np.sqrt(r * r - dx * dx))
        hx, hy = self.size
        c, s = np.cos(self.yaw), np.sin(self.yaw)
        pts = np.array([[sx * hx, sy * hy] for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
        pts = pts @ np.array([[c, s], [-s, c]]) + [cx, cy]
        best = None
        for i in range(4):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % 4]
            if x0 == x1 or not (min(x0, x1) - 1e-12 <= x <= max(x0, x1) + 1e-12):
                continue
            y = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            best = y if best is None else max(best, y)
        return None if best is None else float(best)

    def back_extent(self) -> float:
        """Merkezden en geri (-y) noktaya mesafe (m)."""
        if self.shape == "disk":
            return float(self.size[0])
        hx, hy = self.size
        return float(hx * abs(np.sin(self.yaw)) + hy * abs(np.cos(self.yaw)))

    def overhang_profile(self, half_window: float = 0.006, n: int = 200):
        """x boyunca, +-half_window pencerede GARANTILI tasma (m). Doner: xs, depth."""
        ext = max(self.size) * 1.5
        xs = np.linspace(self.pos[0] - ext, self.pos[0] + ext, n)
        depth = np.full(n, -1.0)
        for i, x in enumerate(xs):
            vals = [self.upper_y(x + dx) for dx in np.linspace(-half_window, half_window, 5)]
            if any(v is None for v in vals):
                continue
            depth[i] = min(vals) - self.edge_y
        return xs, depth

    def best_pinch(self, half_window: float = 0.006):
        """En cok tasan pinch x'i ve o x'teki tasma derinligi."""
        xs, depth = self.overhang_profile(half_window)
        i = int(np.argmax(depth))
        return float(xs[i]), float(depth[i])


def oracle_state(env) -> ObjectState:
    """Simulasyonun gercek nesne durumu (Faz 2 oracle sistemi)."""
    bid = env.cube_body_id
    pos = env.sim.data.body_xpos[bid].copy()
    R = T.quat2mat(T.convert_quat(env.sim.data.body_xquat[bid].copy(), to="xyzw"))
    yaw = float(np.arctan2(R[1, 0], R[0, 0]))
    info = env.obj_info
    size = tuple(env.thin_obj.size[:2]) if info["shape"] == "box" else (float(env.thin_obj.size[0]),)
    return ObjectState(pos=pos, yaw=yaw, thickness=info["thickness"], shape=info["shape"], size=size,
                       edge_y=float(env.table_full_size[1] / 2), table_z=env.table_z)

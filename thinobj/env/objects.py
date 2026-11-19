"""Phase 9.1: objects beyond the flat box / disk (docs/faz9_yol_haritasi.md).

pen   : a solid cylinder (pen / straw). `lying`: axis along the body y (on the table); `upright`: axis along z (in a pen holder)
plate : a thin base disk with a raised rim (ring of box segments): thin, but its graspable edge (the rim) is high (formulation §2.A)
Both are robosuite CompositeObjects (one body, free joint), so placement, `cube_body_id` and the object mask work as for the box."""
from __future__ import annotations

import numpy as np
from robosuite.models.objects import CompositeObject

# A round pen on the frictionless-rolling default contact (condim 3) creeps 4-8 mm in 2 s after the reset; condim 6 with a rolling
# friction coefficient stops it (real pens are often hexagonal for the same reason)
ROLL_FRICTION = 2e-3
_Q_Z_TO_Y = [np.cos(np.pi / 4), -np.sin(np.pi / 4), 0.0, 0.0]      # rotate -90 deg about x: cylinder axis z -> y (wxyz)


def pen_object(name, radius, half_len, mass, friction, upright=False, rgba=(0.95, 0.75, 0.1, 1), **phys):
    vol = np.pi * radius ** 2 * 2 * half_len
    total = [radius, radius, half_len] if upright else [radius, half_len, radius]
    return CompositeObject(name=name, total_size=total, geom_types=["cylinder"], geom_sizes=[[radius, half_len]],
                           geom_locations=[[0.0, 0.0, 0.0]], geom_quats=[None if upright else _Q_Z_TO_Y],
                           geom_names=["pen"], geom_frictions=[(friction, 5e-3, ROLL_FRICTION)], geom_condims=[6], rgba=list(rgba),
                           density=float(mass / vol), locations_relative_to_center=True, **phys)


def _qmul(a, b):
    w1, x1, y1, z1 = a
    w2, x2, y2, z2 = b
    return [w1 * w2 - x1 * x2 - y1 * y2 - z1 * z2, w1 * x2 + x1 * w2 + y1 * z2 - z1 * y2,
            w1 * y2 - x1 * z2 + y1 * w2 + z1 * x2, w1 * z2 + x1 * y2 - y1 * x2 + z1 * w2]


def plate_geometry(radius, rim_h, lip_t, foot_h=0.005, well_t=0.003, well_frac=0.55):
    """Service plate profile (data/service_plate.jpg): a foot ring, a flat well on it, and a rim rising outward from the well edge
    to the lip. Returns the rim slope and the lip underside height above the table (the gap a finger slides into)."""
    r_w = well_frac * radius
    z_a = foot_h + well_t / 2                                  # rim centreline at the well edge
    z_b = rim_h - lip_t / 2                                    # rim centreline at the lip
    alpha = float(np.arctan2(z_b - z_a, radius - r_w))
    lip_gap = float(z_b - (lip_t / 2) / np.cos(alpha))         # underside of the lip, at the outer edge
    return dict(r_w=r_w, z_a=z_a, z_b=z_b, alpha=alpha, lip_gap=lip_gap, foot_r=0.45 * radius, foot_h=foot_h, well_t=well_t)


def plate_object(name, radius, rim_h, lip_t, mass, friction, n_seg=24, rgba=(0.93, 0.9, 0.82, 1), **phys):
    """Service plate (data/service_plate.jpg): foot ring (solid disk of 0.45 R, 5 mm), flat well (0.55 R, 3 mm) on the foot, and a rim of
    `n_seg` tilted boxes (thickness lip_t) rising from the well edge to the lip at height rim_h. The lip hangs above the table, so a
    finger can slide under it. Body origin = centre of the bounding box (half height rim_h / 2)."""
    g = plate_geometry(radius, rim_h, lip_t)
    hz = rim_h / 2
    types = ["cylinder", "cylinder"]
    sizes = [[g["foot_r"], g["foot_h"] / 2], [g["r_w"] + 0.002, g["well_t"] / 2]]
    locs = [[0.0, 0.0, -hz + g["foot_h"] / 2], [0.0, 0.0, -hz + g["foot_h"] + g["well_t"] / 2]]
    quats, names = [None, None], ["foot", "well"]
    L = (radius - g["r_w"]) / np.cos(g["alpha"])
    seg = 2 * radius * np.tan(np.pi / n_seg) + 0.002
    q_pitch = [np.cos(-g["alpha"] / 2), 0.0, np.sin(-g["alpha"] / 2), 0.0]       # tilt the radial axis (local x) up by alpha
    rm, zm = (g["r_w"] + radius) / 2, (g["z_a"] + g["z_b"]) / 2
    for i in range(n_seg):
        a = 2 * np.pi * i / n_seg
        types.append("box")
        sizes.append([L / 2, seg / 2, lip_t / 2])
        locs.append([rm * np.cos(a), rm * np.sin(a), -hz + zm])
        quats.append(_qmul([np.cos(a / 2), 0.0, 0.0, np.sin(a / 2)], q_pitch))
        names.append(f"rim{i}")
    vol = (np.pi * g["foot_r"] ** 2 * g["foot_h"] + np.pi * g["r_w"] ** 2 * g["well_t"] + n_seg * L * seg * lip_t)
    return CompositeObject(name=name, total_size=[radius, radius, hz], geom_types=types, geom_sizes=sizes, geom_locations=locs,
                           geom_quats=quats, geom_names=names, geom_frictions=[(friction, 5e-3, 1e-4)] * len(types),
                           rgba=list(rgba), density=float(mass / vol), locations_relative_to_center=True, **phys)


def body_bottom_z(sim, body_id) -> float:
    """Lowest point of the body's collision geoms (box and cylinder geoms), world z."""
    m, d = sim.model, sim.data
    zs = []
    for g in np.nonzero(m.geom_bodyid == body_id)[0]:
        if m.geom_contype[g] == 0 and m.geom_conaffinity[g] == 0:
            continue                                         # visual only
        p, R, s = d.geom_xpos[g], d.geom_xmat[g].reshape(3, 3), m.geom_size[g]
        if m.geom_type[g] == 6:                              # box: half extent along world z
            zs.append(p[2] - float(np.abs(R[2]) @ s))
        elif m.geom_type[g] == 5:                            # cylinder: axis = local z
            az = abs(R[2, 2])
            zs.append(p[2] - az * s[1] - s[0] * np.sqrt(max(0.0, 1 - az * az)))
        else:
            zs.append(p[2] - float(m.geom_rbound[g]))
    return float(min(zs))

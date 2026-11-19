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


def plate_object(name, radius, base_t, rim_h, rim_t, mass, friction, n_seg=16, rgba=(0.85, 0.85, 0.8, 1), **phys):
    """Base disk (thickness base_t) + rim of `n_seg` boxes (rim_t thick, rim_h tall measured from the bottom). Body origin = the centre
    of the bounding box (half height rim_h / 2)."""
    hz = rim_h / 2
    types, sizes, locs, quats, names = ["cylinder"], [[radius, base_t / 2]], [[0.0, 0.0, -hz + base_t / 2]], [None], ["base"]
    seg = 2 * (radius - rim_t / 2) * np.tan(np.pi / n_seg) + 1e-4
    for i in range(n_seg):
        a = 2 * np.pi * i / n_seg
        rr = radius - rim_t / 2
        types.append("box")
        sizes.append([rim_t / 2, seg / 2, hz])
        locs.append([rr * np.cos(a), rr * np.sin(a), 0.0])
        quats.append([np.cos(a / 2), 0.0, 0.0, np.sin(a / 2)])
        names.append(f"rim{i}")
    vol = np.pi * radius ** 2 * base_t + n_seg * rim_t * seg * (rim_h - base_t)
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

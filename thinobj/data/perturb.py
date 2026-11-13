"""Faz 4: kontrolu bilerek bozma. Her bolum icin rastgele bir veya iki hata ailesi secilir (veya hic bozma yok)."""
from __future__ import annotations

from dataclasses import fields, replace

import numpy as np

from ..config import PerturbCfg

# aile -> (alan, aralik, imzali mi)
FAMILIES = {
    "push_high": [("push_dz", (0.012, 0.035), False)],
    "push_lateral": [("push_dx", (0.012, 0.030), True)],
    "push_fast": [("push_speed_scale", (2.0, 4.0), False)],
    "push_far": [("push_extra", (0.006, 0.030), False)],
    "pinch_x": [("pinch_dx", (0.010, 0.030), True)],
    "pinch_shallow": [("pinch_dy", (0.004, 0.020), False)],
    "pinch_z": [("pinch_dz", (0.004, 0.012), True)],
    "weak_grip": [("grip_cmd", (-0.2, 0.6), False)],
    "fast_lift": [("lift_speed", (2.0, 3.3), False)],
}


def sample(rng: np.random.Generator, p_nominal: float = 0.25, p_double: float = 0.3):
    """Doner: (PerturbCfg, aile adlari listesi). p_nominal olasilikla bozma yok."""
    if rng.random() < p_nominal:
        return PerturbCfg(), []
    k = 2 if rng.random() < p_double else 1
    names = list(rng.choice(list(FAMILIES), size=k, replace=False))
    kw = {}
    for n in names:
        for field, (lo, hi), signed in FAMILIES[n]:
            v = rng.uniform(lo, hi)
            kw[field] = float(v * rng.choice([-1, 1]) if signed else v)
    return PerturbCfg(**kw), names

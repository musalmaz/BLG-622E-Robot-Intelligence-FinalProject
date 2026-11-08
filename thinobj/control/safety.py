"""Guvenlik katmani: temas kuvveti sinirini asarsa dur ve geri cekil."""
from __future__ import annotations

from dataclasses import dataclass

import mujoco
import numpy as np


def _is_robot(name: str) -> bool:
    return name.startswith(("robot0_", "gripper0_"))


def contact_summary(env) -> dict:
    """Robotun temaslarindaki normal kuvvetler (N): masa, nesne ve en buyuk tek temas."""
    m, d = env.sim.model._model, env.sim.data._data
    out = {"robot_table": 0.0, "robot_object": 0.0, "robot_max": 0.0, "max_pair": ""}
    f6 = np.zeros(6)
    for i in range(d.ncon):
        c = d.contact[i]
        b1, b2 = m.body(m.geom_bodyid[c.geom1]).name, m.body(m.geom_bodyid[c.geom2]).name
        r1, r2 = _is_robot(b1), _is_robot(b2)
        if not (r1 or r2):
            continue
        mujoco.mj_contactForce(m, d, i, f6)
        fn = abs(f6[0])
        other = b2 if r1 else b1
        if r1 and r2:                     # kendi icinde temas (parmak-parmak vb.) sayilmaz
            continue
        if fn > out["robot_max"]:
            out["robot_max"] = fn
            out["max_pair"] = f"{m.geom(c.geom1).name or b1}|{m.geom(c.geom2).name or b2}"
        g_other = c.geom2 if r1 else c.geom1
        gname = m.geom(g_other).name
        if "table" in gname or other == "table":
            out["robot_table"] += fn
        elif "thin" in gname or "thin" in other:
            out["robot_object"] += fn
    return out


@dataclass
class SafetyStatus:
    violated: bool = False
    reason: str = ""
    value: float = 0.0
    detail: str = ""


class SafetyLayer:
    def __init__(self, cfg):
        self.cfg = cfg.control

    def check(self, env) -> SafetyStatus:
        s = contact_summary(env)
        if s["robot_table"] > self.cfg.f_table_max:
            return SafetyStatus(True, "robot_table_force", s["robot_table"])
        other = s["robot_max"] if s["robot_object"] == 0 else 0.0  # nesne ile temas serbest (itme/kavrama)
        if other > self.cfg.f_link_max:
            return SafetyStatus(True, "robot_contact_force", other, s["max_pair"])
        return SafetyStatus()

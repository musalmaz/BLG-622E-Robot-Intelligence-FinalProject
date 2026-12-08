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
        # a flex (cloth) side of a contact has geom -1 and its flex id in c.flex: it counts as the object
        n1 = m.body(m.geom_bodyid[c.geom1]).name if c.geom1 >= 0 else "flex:" + mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_FLEX, c.flex[0])
        n2 = m.body(m.geom_bodyid[c.geom2]).name if c.geom2 >= 0 else "flex:" + mujoco.mj_id2name(m, mujoco.mjtObj.mjOBJ_FLEX, c.flex[1])
        r1, r2 = _is_robot(n1), _is_robot(n2)
        if not (r1 or r2) or (r1 and r2):         # no robot, or a robot self contact (finger-finger etc.)
            continue
        mujoco.mj_contactForce(m, d, i, f6)
        fn = abs(f6[0])
        g1 = m.geom(c.geom1).name if c.geom1 >= 0 else ""
        g2 = m.geom(c.geom2).name if c.geom2 >= 0 else ""
        if fn > out["robot_max"]:
            out["robot_max"] = fn
            out["max_pair"] = f"{g1 or n1}|{g2 or n2}"
        other, gname = (n2, g2) if r1 else (n1, g1)
        if "table" in gname or other == "table":
            out["robot_table"] += fn
        elif "thin" in gname or "thin" in other or other.startswith("flex:"):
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

"""Faz 4: adim basina kayit. Iki ayri blok:

  X (model girdisi)  : faz, eylem, gripper acikligi, eklem torklari, uc islevci pozu, ALGI ciktilari (kontrolun kullandigi durum tahmini)
  G (yalniz ETIKET)  : gercek nesne pozu/yuksekligi, temas kuvvetleri, nesne-uc islevci goreli konumu. Modele girdi OLARAK VERILMEZ.
"""
from __future__ import annotations

import mujoco
import numpy as np
from robosuite.utils import transform_utils as T

from ..perception.depth import _geom_ids

X_NAMES = (["phase"] + [f"act{i}" for i in range(7)] + ["grip_width"] + [f"tau{i}" for i in range(7)]
           + ["eef_x", "eef_y", "eef_z", "eef_qx", "eef_qy", "eef_qz", "eef_qw"]
           + ["p_valid", "p_fresh", "p_thick", "p_x", "p_y", "p_yaw", "p_sig_thick", "p_overhang", "p_edge_dist"])
G_NAMES = ["obj_x", "obj_y", "obj_z", "obj_yaw", "obj_height", "f_pad1", "f_pad2", "f_other", "f_obj_table",
           "rel_x", "rel_y", "rel_z", "com_past_edge"]
XI = {n: i for i, n in enumerate(X_NAMES)}
GI = {n: i for i, n in enumerate(G_NAMES)}


class StepRecorder:
    def __init__(self, env, cfg):
        self.env, self.cfg = env, cfg
        m = env.sim.model._model
        self.m, self.d = m, env.sim.data._data
        self.obj_geoms = set(int(g) for g in _geom_ids(env))
        self.pads = {1: set(), 2: set()}
        self.table = set()
        for g in range(m.ngeom):
            n = m.geom(g).name
            if n.endswith("finger1_pad_collision"):
                self.pads[1].add(g)
            elif n.endswith("finger2_pad_collision"):
                self.pads[2].add(g)
            elif n == "table_collision":
                self.table.add(g)
        self.robot_bodies = {b for b in range(m.nbody) if m.body(b).name.startswith(("robot0_", "gripper0_"))}
        self._ov_cache = (None, np.nan)

    def _overhang(self, s):
        if s is None:
            return np.nan
        if self._ov_cache[0] is s:
            return self._ov_cache[1]
        v = s.best_pinch()[1]
        self._ov_cache = (s, v)
        return v

    def _contacts(self):
        m, d = self.m, self.d
        f1 = f2 = fo = ft = 0.0
        f6 = np.zeros(6)
        for i in range(d.ncon):
            c = d.contact[i]
            g1, g2 = int(c.geom1), int(c.geom2)
            if g1 in self.obj_geoms:
                o = g2
            elif g2 in self.obj_geoms:
                o = g1
            else:
                continue
            mujoco.mj_contactForce(m, d, i, f6)
            fn = abs(f6[0])
            if o in self.pads[1]:
                f1 += fn
            elif o in self.pads[2]:
                f2 += fn
            elif o in self.table:
                ft += fn
            elif int(m.geom_bodyid[o]) in self.robot_bodies:
                fo += fn
        return f1, f2, fo, ft

    def record(self, obs, act, phase, state, fresh):
        env = self.env
        eq = obs["robot0_eef_quat"]
        sv = state is not None
        x = [phase] + list(act[:7]) + [float(obs["gripper_width"])] + list(obs["joint_torques"]) \
            + list(obs["robot0_eef_pos"]) + list(eq)
        if sv:
            x += [1.0, float(fresh), state.thickness, state.pos[0], state.pos[1], state.yaw, state.sigma_thickness,
                  self._overhang(state), state.edge_y - state.pos[1]]
        else:
            x += [0.0, 0.0] + [np.nan] * 7
        bid = env.cube_body_id
        pos = self.d.xpos[bid].copy()
        R = T.quat2mat(T.convert_quat(self.d.xquat[bid].copy(), to="xyzw"))
        yaw = float(np.arctan2(R[1, 0], R[0, 0]))
        f1, f2, fo, ft = self._contacts()
        rel = pos - obs["robot0_eef_pos"]
        g = [pos[0], pos[1], pos[2], yaw, env.object_height(), f1, f2, fo, ft, rel[0], rel[1], rel[2],
             float(pos[1] > env.table_full_size[1] / 2)]
        return np.asarray(x, np.float32), np.asarray(g, np.float32)

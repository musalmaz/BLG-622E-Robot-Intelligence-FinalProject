"""Dunya cercevesinde konum+yonelim P-denetleyicisi (OSC delta eylemlerine cevirir)."""
from __future__ import annotations

import numpy as np
from robosuite.utils import transform_utils as T

# El asagi bakar, parmaklar dunya x ekseninde kapanir (itme icin)
R_DOWN = np.stack([[0, -1, 0], [-1, 0, 0], [0, 0, -1]], axis=1).astype(float)  # robot -y'ye bakarken baslangic yonelimi
# El -y'ye bakar, parmaklar z'de kapanir (kenardan ince nesneyi kalinligindan kavramak icin)
R_PINCH = np.stack([[-1, 0, 0], [0, 0, -1], [0, -1, 0]], axis=1).astype(float)


class ArmController:
    def __init__(self, env, cfg):
        self.cfg = cfg.control
        yaw = np.deg2rad(cfg.env.thin.robot_yaw_deg)
        # OSC delta eylemleri taban cercevesinde; dunya -> taban donusumu
        self.Rb = T.euler2mat([0, 0, yaw])
        self.action_dim = env.action_dim
        self.base_xy = np.asarray(cfg.env.thin.robot_base_xy, float)

    def yawed(self, R, target_xy):
        """Yatay kavrama yonelimini tabandan hedefe dogru (radyal) cevirir: bilek limitlerine takilmamak icin."""
        d = np.asarray(target_xy, float) - self.base_xy
        psi = np.arctan2(d[0], -d[1])
        return T.euler2mat([0, 0, psi]) @ R

    def errors(self, obs, pos, R):
        ep = np.asarray(pos) - obs["robot0_eef_pos"]
        er = T.quat2axisangle(T.mat2quat(R @ T.quat2mat(obs["robot0_eef_quat"]).T))
        return ep, er

    def action(self, obs, pos, R, grip: float, speed: float = 1.0):
        """Hedef (pos, R) icin eylem + (konum hatasi, yonelim hatasi) normlari."""
        ep, er = self.errors(obs, pos, R)
        a = np.zeros(self.action_dim)
        dp = np.clip(self.cfg.kp * ep, -speed, speed)
        a[:3] = self.Rb.T @ dp
        a[3:6] = self.Rb.T @ np.clip(self.cfg.kr * er, -self.cfg.rot_speed, self.cfg.rot_speed)
        a[-1] = grip
        return a, float(np.linalg.norm(ep)), float(np.linalg.norm(er))

    def reached(self, ep_n, er_n, tol=None):
        return ep_n < (tol or self.cfg.pos_tol) and er_n < self.cfg.rot_tol
# R_DOWN'dan R_PINCH'e giden yol: once dikey eksende 90 derece don (parmaklar y'de kapanir), sonra pitch ile yatay
R_MID = np.stack([[-1, 0, 0], [0, 1, 0], [0, 0, -1]], axis=1).astype(float)

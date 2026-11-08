"""Bos deney altyapisi: ayarla ortami kur, politikayi calistir, her seyi kaydet."""
from __future__ import annotations

import os

os.environ.setdefault("MUJOCO_GL", "egl")

import numpy as np
import robosuite as suite

from ..config import Config
from ..logger import RunLogger


def make_env(cfg: Config):
    e = cfg.env
    return suite.make(
        e.task, robots=e.robot, has_renderer=False, has_offscreen_renderer=True,
        use_camera_obs=True, camera_names=e.camera_names,
        camera_heights=e.camera_height, camera_widths=e.camera_width,
        control_freq=e.control_freq, horizon=e.horizon, ignore_done=True,
        reward_shaping=True,
    )


def null_policy(obs, action_dim: int) -> np.ndarray:
    """Faz 0 yer tutucusu: hareketsiz. Faz 2'de primitiflerle degisecek."""
    return np.zeros(action_dim)


def _signals(env, obs, cfg: Config, reward: float) -> dict:
    s = {"reward": reward, "eef_pos": obs["robot0_eef_pos"]}
    # Ablasyon anahtarlari: kapaliysa sinyal kaydedilmez/modele verilmez
    if cfg.ablation.use_gripper_width:
        s["gripper_qpos"] = obs["robot0_gripper_qpos"]
    if cfg.ablation.use_torque:
        r = env.robots[0]
        # robot.torques 1.5.2'de None; aktuator kuvvetini MuJoCo'dan oku
        s["joint_torque"] = env.sim.data.actuator_force[r._ref_arm_joint_actuator_indexes]
    return s


def run(cfg: Config, logger: RunLogger | None = None) -> RunLogger:
    own = logger is None
    logger = logger or RunLogger(cfg)
    env = make_env(cfg)
    cam = f"{cfg.env.camera_names[0]}_image"
    try:
        for ep in range(cfg.num_episodes):
            seed = cfg.seed + ep
            np.random.seed(seed)
            obs = env.reset()
            logger.start_episode(ep, seed)
            for step in range(cfg.env.horizon):
                action = null_policy(obs, env.action_dim)
                obs, reward, _, _ = env.step(action)
                logger.signals(step, **_signals(env, obs, cfg, reward))
                logger.frame(obs[cam])
            logger.end_episode(steps=cfg.env.horizon, success=bool(env._check_success()))
    finally:
        env.close()
        if own:
            logger.close()
    return logger

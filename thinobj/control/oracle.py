"""Oracle sistem: simulasyonun gercek nesne durumuyla durum makinesini calistirir."""
from __future__ import annotations

import numpy as np

from .arm import ArmController
from .fsm import Ctx, StrategyFSM


def run_oracle_episode(env, cfg, logger=None, seed=None, max_steps=1500):
    """Bir bolum calistirir. Doner: dict(success, result, steps, ...)."""
    if seed is not None:
        env.reseed(seed)
    obs = env.reset()
    arm = ArmController(env, cfg)
    ctx = Ctx(env, cfg, arm, obs, seed=seed)
    log = (lambda name, **kw: logger.event(name, **kw)) if logger else (lambda *a, **k: None)
    fsm = StrategyFSM(ctx, cfg.control.strategy, on_event=log)
    steps, dropped = 0, False
    while steps < max_steps:
        a = fsm.step()
        if a is None:
            break
        obs, *_ = env.step(a)
        ctx.obs = obs
        steps += 1
        if logger is not None:
            logger.signals(steps, eef_pos=obs["robot0_eef_pos"], gripper_width=obs["gripper_width"],
                           joint_torque=obs["joint_torques"], obj_pos=obs["cube_pos"])
            logger.frame(env.sim.render(camera_name=cfg.log.video_camera or "frontview", width=640, height=480)
                         ) if cfg.log.video else None
    success = bool(env._check_success())
    return dict(success=success, result=fsm.result, steps=steps, seed=seed, **{k: v for k, v in ctx.info.items()
                                                                     if isinstance(v, (int, float, str, bool))})

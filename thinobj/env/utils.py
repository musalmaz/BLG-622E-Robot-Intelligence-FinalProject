"""Elle surme/test icin yardimcilar."""
import numpy as np


def goto(env, target, gripper=1.0, tol=0.004, max_steps=80, gain=8.0):
    """Delta-OSC denetleyicisiyle uc islevciyi `target` dunya konumuna goturur.
    gripper: +1 kapali, -1 acik. Son gozlemi doner."""
    obs = env._get_observations() if not hasattr(env, "_last_obs") else env._last_obs
    for _ in range(max_steps):
        err = np.asarray(target) - obs["robot0_eef_pos"]
        if np.linalg.norm(err) < tol:
            break
        a = np.zeros(env.action_dim)
        a[:3] = np.clip(gain * err, -1, 1)
        a[-1] = gripper
        obs, *_ = env.step(a)
        env._last_obs = obs
    return obs

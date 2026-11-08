import os
os.environ.setdefault("MUJOCO_GL", "egl")
import numpy as np
import pytest

from thinobj.config import load_config
from thinobj.env.utils import goto
from thinobj.experiments.runner import make_env

SMALL = ["env.camera_height=64", "env.camera_width=64"]


def _env(*ov, seed=1):
    env = make_env(load_config("configs/default.yaml", list(ov) + SMALL))
    env.reseed(seed)
    obs = env.reset()
    env._last_obs = obs
    return env, obs


@pytest.mark.parametrize("th", [2, 5, 10])
@pytest.mark.parametrize("shape", ["box", "disk"])
def test_push_slides_without_sinking(th, shape):
    """Faz 1 gecis olcutu: elle itme komutunda nesne gercekci kayar, masaya gomulmez."""
    env, obs = _env(f"env.thin.thickness_mm={th}", f"env.thin.shape={shape}")
    o0 = obs["cube_pos"].copy()
    r = env.obj_info["radius"]
    rest_z = 0.8 + th / 2000
    assert abs(o0[2] - rest_z) < 1e-3                       # dogmasi: masaya gomulu/havada degil
    start = o0 + np.array([0, -(r + 0.03), 0]); start[2] = 0.83
    goto(env, start)
    start[2] = 0.807
    goto(env, start, tol=0.0015, max_steps=120)
    goto(env, start + [0, 0.10, 0], tol=0.002, max_steps=60)
    for _ in range(20):
        obs, *_ = env.step(np.r_[np.zeros(env.action_dim - 1), 1.0])
    o1 = obs["cube_pos"]
    assert 0.03 < o1[1] - o0[1] < 0.11                      # itilen yonde anlamli kayma
    assert abs(o1[2] - rest_z) < 1.5e-3                     # gomulme / tirmanma yok
    env.close()


def test_edge_reachable_and_wall_free():
    env, obs = _env()
    hy = env.table_full_size[1] / 2
    obs = goto(env, np.array([0.0, hy - 0.02, 0.84]), gripper=-1, tol=0.01, max_steps=150)
    assert np.linalg.norm(obs["robot0_eef_pos"] - [0.0, hy - 0.02, 0.84]) < 0.02
    # masa kenarinda collision duvari yok: sahnedeki carpisma geomlari yalniz masa/robot/nesne
    m = env.sim.model._model
    names = [m.geom(i).name for i in range(m.ngeom) if m.geom_contype[i] and "wall" in m.geom(i).name]
    assert names == []
    env.close()


def test_randomization_and_reproducibility():
    def info(seed):
        env, obs = _env("env.thin.shape=random", seed=seed)
        out = (dict(env.obj_info), obs["cube_pos"].copy())
        env.close()
        return out
    (a, pa), (b, pb), (a2, pa2) = info(0), info(1), info(0)
    assert a == a2 and np.allclose(pa, pa2)                 # ayni tohum -> ayni sahne
    assert (a["mass"], a["friction"]) != (b["mass"], b["friction"]) and not np.allclose(pa, pb)
    assert 0.005 <= a["mass"] <= 0.030 and 0.3 <= a["friction"] <= 0.8


def test_success_requires_2s_in_air():
    env, obs = _env()
    jn = env.thin_obj.joints[0]
    hold = env.hold_steps
    assert hold == 40
    for i in range(hold + 2):
        pos = np.r_[obs["cube_pos"][:2], 0.8 + 0.1]
        env.sim.data.set_joint_qpos(jn, np.r_[pos, 1, 0, 0, 0])
        env.sim.data.set_joint_qvel(jn, np.zeros(6))
        obs, *_ = env.step(np.zeros(env.action_dim))
        assert env._check_success() == (i + 1 >= hold)      # tam 2 s sonra basari
    # dusurunce sayac sifirlanir
    env.sim.data.set_joint_qpos(jn, np.r_[obs["cube_pos"][:2], 0.8005, 1, 0, 0, 0])
    env.step(np.zeros(env.action_dim))
    assert not env._check_success()
    env.close()


def test_observations_and_stereo():
    env, obs = _env()
    for k in ("gripper_width", "joint_torques", "cube_pos", "stereo_left_image", "stereo_right_image"):
        assert k in obs
    assert obs["joint_torques"].shape == (7,)
    assert not np.array_equal(obs["stereo_left_image"], obs["stereo_right_image"])
    # kamera baseline'i 12 cm
    d = env.sim.data.cam_xpos
    il, ir = env.sim.model.camera_name2id("stereo_left"), env.sim.model.camera_name2id("stereo_right")
    assert abs(np.linalg.norm(d[il] - d[ir]) - 0.12) < 1e-6
    env.close()

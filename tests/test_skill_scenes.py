"""Phase 9.1: skill scenes build, settle and report the reachable edge height h_e."""
import numpy as np
import pytest

from thinobj.config import load_config
from thinobj.env.scenarios import SKILL_SCENES, scene_override
from thinobj.experiments.runner import make_env


def _settled(scene, th, seed=1, steps=30):
    cfg = load_config("configs/final.yaml", scene_override(scene) + [f"env.thin.thickness_mm={th}"])
    env = make_env(cfg)
    env.reseed(seed)
    env.reset()
    p0 = env.sim.data.body_xpos[env.cube_body_id].copy()
    for _ in range(steps):
        env.step(np.zeros(env.action_dim))
    return env, p0


@pytest.mark.parametrize("scene", list(SKILL_SCENES))
def test_scene_settles(scene):
    th = SKILL_SCENES[scene][2][0]
    env, p0 = _settled(scene, th)
    try:
        p1 = env.sim.data.body_xpos[env.cube_body_id]
        # no rolling / falling after the reset (pen: condim 6). Holder: the 16-gon inner wall lets the pen's foot slide up to ~4 mm into
        # a corner at some lean azimuths before it rests (8 mm pen, seed 1: 3.7 mm, then still)
        assert np.linalg.norm(p1 - p0) < (0.005 if scene == "pen_holder" else 0.003)
        assert float(np.linalg.norm(env.sim.data.cvel[env.cube_body_id])) < 0.01
        info = env.obj_info
        if scene == "pen_holder":
            assert -0.095 < env.object_height() < -0.08             # bottom on the table, reference = holder rim (9 cm)
            assert 0.0 < info["h_e"] < 2 * info["length"]
            assert np.linalg.norm(p1[:2] - env.holder_center) < env.thin.holder_inner_radius + 0.03
            assert len(env.wall_info) == env.HOLDER_SEG
        else:
            assert abs(env.object_height()) < 0.001                 # resting on the table
        if scene == "pen_table":
            assert info["pose"] == "lying" and np.isclose(info["h_e"], th / 1000)
        if scene == "plate_table":
            assert env.thin.plate_rim_height[0] <= info["h_e"] <= env.thin.plate_rim_height[1]
        if scene == "card_drawer":
            inner = env.drawer_inner
            r = info["radius"]
            assert inner["x"][0] < p1[0] - r and p1[0] + r < inner["x"][1]
            assert inner["y"][0] < p1[1] - r and p1[1] + r < inner["y"][1]          # walls on all four sides: no free edge
            assert inner["y"][1] < env.table_full_size[1] / 2
    finally:
        env.close()


def test_holder_needs_a_pen():
    cfg = load_config("configs/final.yaml", ["env.thin.scenario=holder", "env.thin.shape=box"])
    with pytest.raises(ValueError):
        make_env(cfg)

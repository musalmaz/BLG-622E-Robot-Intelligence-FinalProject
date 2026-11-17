"""Faz 8: DexDiff-like scenarios (walls are placed per episode, outside the object's circumscribed circle)."""
import numpy as np
import pytest

from thinobj.config import load_config
from thinobj.env.scenarios import SCENARIOS, override
from thinobj.experiments.runner import make_env


@pytest.mark.parametrize("sc", SCENARIOS)
def test_scenario_builds_and_walls_clear_the_object(sc):
    env = make_env(load_config("configs/oracle.yaml", override(sc) + ["env.thin.shape=box"]))
    env.reseed(3)
    env.reset()
    pos = env.sim.data.body_xpos[env.cube_body_id]
    r = env.obj_info["radius"]
    walls = getattr(env, "wall_info", {}) if env.thin.scenario in ("basic", "surround") else {}
    assert set(walls) == set(env.WALLS[sc])
    for n, w in walls.items():
        (cx, cy, _), (sx, sy, _) = w["pos"], w["size"]
        dx, dy = max(abs(pos[0] - cx) - sx, 0), max(abs(pos[1] - cy) - sy, 0)
        assert np.hypot(dx, dy) > r, n                     # wall clears the object's circumscribed circle
    if sc == "broad":
        hy = env.table_full_size[1] / 2
        assert hy - pos[1] >= r + 0.005 - 1e-6                         # object on the table
        assert pos[1] - r - 0.02 >= env.thin.broad_pusher_y_min - 1e-3   # pusher start within arm reach
    env.close()

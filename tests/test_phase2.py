import os
os.environ.setdefault("MUJOCO_GL", "egl")
import numpy as np
import pytest

from thinobj.config import load_config
from thinobj.control import ArmController, Ctx, StrategyFSM
from thinobj.control.arm import R_DOWN
from thinobj.control.oracle import run_oracle_episode
from thinobj.control.safety import SafetyLayer
from thinobj.experiments.runner import make_env
from thinobj.perception.state import oracle_state


def _cfg(*ov):
    return load_config("configs/oracle.yaml", ["env.camera_height=64", "env.camera_width=64", *ov])


def test_object_state_geometry():
    env = make_env(_cfg()); env.reseed(0); env.reset()
    s = oracle_state(env)
    assert s.shape == "box" and abs(s.thickness - 0.005) < 1e-9
    assert s.edge_y == pytest.approx(0.3)
    xs, depth = s.best_pinch()
    assert depth < 0                      # baslangicta nesne masanin icinde
    s.pos = np.array([0.0, 0.29, 0.8]); s.yaw = 0.0   # kutu kenara tasmis
    assert s.best_pinch()[1] == pytest.approx(0.29 + s.size[1] - 0.3, abs=1e-6)
    env.close()


@pytest.mark.parametrize("th", [2, 5, 10])
def test_oracle_episode_succeeds(th):
    """Faz 2 gecis olcutu (tek tohum): tam durum makinesi nesneyi 2 s havada tutar."""
    # adaptive overhang (the mode used in all Phase 3 evaluations); in the book scene fixed mode fails seed 0 at 2 mm
    # (19/20 over 20 seeds), adaptive gets 20/20, so this single-seed gate uses adaptive.
    cfg = _cfg(f"env.thin.thickness_mm={th}", "control.overhang_mode=adaptive")
    env = make_env(cfg)
    r = run_oracle_episode(env, cfg, seed=0)
    env.close()
    assert r["success"], r


def test_safety_layer_stops_and_retreats():
    """Masaya kuvvetle bastirilirsa guvenlik katmani tetiklenir ve durum makinesi geri cekilip biter."""
    cfg = _cfg("control.f_table_max=5")        # cok dusuk sinir -> hemen tetiklenir
    env = make_env(cfg); env.reseed(0); obs = env.reset()
    ctx = Ctx(env, cfg, ArmController(env, cfg), obs)
    events = []
    fsm = StrategyFSM(ctx, "slide_pinch", on_event=lambda n, **k: events.append((n, k)))
    for _ in range(600):
        a = fsm.step()
        if a is None:
            break
        ctx.obs, *_ = env.step(a)
    env.close()
    assert any(n == "safety" for n, _ in events)
    assert fsm.result.startswith("safety:")


def test_book_starts_fully_on_table():
    """Regression: the book scene must not start with the object already overhanging the table edge."""
    cfg = _cfg()
    env = make_env(cfg)
    for seed in range(12):
        env.reseed(seed); env.reset()
        s = oracle_state(env)
        assert s.best_pinch()[1] < 0, (seed, s.best_pinch())
    env.close()

import json
import pytest

from thinobj.config import load_config
from thinobj.experiments.runner import run


def test_defaults_and_override():
    cfg = load_config("configs/default.yaml", ["ablation.recovery_on=false", "seed=7", "ablation.perception=stereo"])
    assert cfg.ablation.recovery_on is False and cfg.seed == 7 and cfg.ablation.perception == "stereo"


def test_invalid_choice_and_unknown_key():
    with pytest.raises(ValueError):
        load_config("configs/default.yaml", ["ablation.perception=lidar"])
    with pytest.raises(KeyError):
        load_config("configs/default.yaml", ["ablation.nope=1"])


def test_end_to_end_logging(tmp_path):
    cfg = load_config("configs/default.yaml", ["env.horizon=10", "env.camera_height=64", "env.camera_width=64",
                                               f"log.root={tmp_path}", "ablation.use_torque=false"])
    lg = run(cfg)
    d = lg.dir
    for f in ("config.yaml", "meta.json", "signals.csv", "events.jsonl", "video_ep000.mp4"):
        assert (d / f).exists(), f
    header = (d / "signals.csv").read_text().splitlines()[0]
    assert "gripper_qpos_0" in header and "joint_torque_0" not in header  # anahtar calisiyor
    assert json.loads((d / "meta.json").read_text())["seed"] == 0
    events = [json.loads(l)["event"] for l in (d / "events.jsonl").read_text().splitlines()]
    assert events == ["episode_start", "object", "episode_end"]


def test_torque_logged_when_enabled(tmp_path):
    cfg = load_config("configs/default.yaml", ["env.horizon=5", "env.camera_height=64", "env.camera_width=64",
                                               f"log.root={tmp_path}", "log.video=false"])
    header = (run(cfg).dir / "signals.csv").read_text().splitlines()[0]
    assert "joint_torque_6" in header

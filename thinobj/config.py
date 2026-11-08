"""YAML tabanli ayar sistemi ve ablasyon anahtarlari."""
from __future__ import annotations

import copy
from dataclasses import MISSING, asdict, dataclass, field, is_dataclass
from pathlib import Path

import yaml

# Ablasyon anahtarlari icin gecerli degerler
CHOICES = {
    "perception": ("oracle", "noisy_depth", "stereo"),
    "monitor": ("rule", "learned"),
    "planner": ("rule", "vlm"),
}


@dataclass
class AblationCfg:
    recovery_on: bool = True
    use_torque: bool = True
    use_gripper_width: bool = True
    perception: str = "oracle"
    monitor: str = "rule"
    planner: str = "rule"

    def validate(self) -> None:
        for k, allowed in CHOICES.items():
            v = getattr(self, k)
            if v not in allowed:
                raise ValueError(f"ablation.{k}={v!r} gecersiz; secenekler: {allowed}")
        for k in ("recovery_on", "use_torque", "use_gripper_width"):
            if not isinstance(getattr(self, k), bool):
                raise ValueError(f"ablation.{k} bool olmali")


@dataclass
class EnvCfg:
    task: str = "Lift"
    robot: str = "Panda"
    horizon: int = 200
    control_freq: int = 20
    camera_names: list = field(default_factory=lambda: ["agentview"])
    camera_height: int = 256
    camera_width: int = 256


@dataclass
class LogCfg:
    root: str = "runs"
    video: bool = True
    video_fps: int = 20


@dataclass
class Config:
    name: str = "debug"
    seed: int = 0
    num_episodes: int = 1
    env: EnvCfg = field(default_factory=EnvCfg)
    ablation: AblationCfg = field(default_factory=AblationCfg)
    log: LogCfg = field(default_factory=LogCfg)

    def to_dict(self) -> dict:
        return asdict(self)


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _build(cls, d: dict):
    """Ic ice dataclass'lari sozlukten kurar; bilinmeyen anahtarda hata verir."""
    known = cls.__dataclass_fields__
    unknown = set(d) - set(known)
    if unknown:
        raise KeyError(f"{cls.__name__}: bilinmeyen anahtar(lar) {sorted(unknown)}")
    kwargs = {}
    for k, v in d.items():
        f = known[k]
        sub = f.default_factory() if f.default_factory is not MISSING else None
        kwargs[k] = _build(type(sub), v) if is_dataclass(sub) and isinstance(v, dict) else v
    return cls(**kwargs)


def _parse_override(s: str) -> dict:
    """'ablation.recovery_on=false' -> {'ablation': {'recovery_on': False}}"""
    key, _, raw = s.partition("=")
    if not _:
        raise ValueError(f"override 'anahtar=deger' bicimde olmali: {s!r}")
    val = yaml.safe_load(raw)
    d: dict = {}
    cur = d
    parts = key.split(".")
    for p in parts[:-1]:
        cur[p] = {}
        cur = cur[p]
    cur[parts[-1]] = val
    return d


def load_config(path: str | Path | None = None, overrides: list[str] | None = None) -> Config:
    base = Config().to_dict()
    if path:
        with open(path) as f:
            base = _merge(base, yaml.safe_load(f) or {})
    for o in overrides or []:
        base = _merge(base, _parse_override(o))
    cfg = _build(Config, base)
    cfg.ablation.validate()
    return cfg

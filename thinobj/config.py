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
class ThinCfg:
    """ThinLift gorevi: ince nesne, sahne ve rastgelelik ayarlari (SI birimleri, kalinlik mm)."""
    shape: str = "box"                 # box | disk | random
    thickness_mm: float = 5.0          # 2 | 5 | 10
    box_half_xy: list = field(default_factory=lambda: [0.030, 0.020])   # kutu yari kenarlari (m)
    disk_radius: float = 0.030         # disk yaricapi (m)
    size_scale_range: list = field(default_factory=lambda: [0.85, 1.15])  # xy boyut rastgeleligi
    mass_range: list = field(default_factory=lambda: [0.005, 0.030])      # kg
    friction_range: list = field(default_factory=lambda: [0.3, 0.8])      # nesne surtunmesi
    table_friction: float = 0.3
    table_size: list = field(default_factory=lambda: [0.8, 0.6])          # x, y (m); +y kenari duvarsiz
    x_range: list = field(default_factory=lambda: [-0.05, 0.10])          # masa merkezine gore
    edge_dist_range: list = field(default_factory=lambda: [0.06, 0.20])   # nesne merkezi - +y kenari (m)
    yaw_range_deg: list = field(default_factory=lambda: [-180.0, 180.0])
    lift_height: float = 0.04          # "havada" sayilmak icin alt yuzeyin masadan yuksekligi (m)
    hold_time_s: float = 2.0           # havada kalma suresi
    table_texture: bool = True         # stereo icin dokulu masa
    # Cift RGB kamera (stereo): paralel eksenli, baseline metre
    stereo_baseline: float = 0.12
    stereo_pos: list = field(default_factory=lambda: [0.35, 0.10, 1.30])  # cift merkezi (dunya)
    stereo_target: list = field(default_factory=lambda: [0.02, 0.15, 0.80])
    stereo_fovy: float = 45.0


@dataclass
class EnvCfg:
    task: str = "ThinLift"             # ThinLift | Lift (eski)
    thin: ThinCfg = field(default_factory=ThinCfg)
    robot: str = "Panda"
    horizon: int = 200
    control_freq: int = 20
    camera_names: list = field(default_factory=lambda: ["stereo_left", "stereo_right"])
    camera_height: int = 256
    camera_width: int = 256


@dataclass
class LogCfg:
    root: str = "runs"
    video: bool = True
    video_fps: int = 20
    video_camera: str = "frontview"   # bos birakilirsa stereo cift kaydedilir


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

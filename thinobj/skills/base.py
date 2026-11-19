"""Phase 9: skill interface (docs/faz9_yol_haritasi.md, "İnce Nesne Kavrama Beceri Tabanlı Formülasyon.md").

A skill = an applicability condition phi_k(scene features), parameters computed from the geometry (config overrides), a phase list
for the state machine and a recovery spec for the closed loop. The selector (9.7) only chooses among applicable skills."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np


@dataclass(frozen=True)
class GripperSpec:
    """Panda hand constants. `l_c` and `h_min` are NOT calibrated yet (9.3 measures them by direct-grasp trials on thinner and thinner
    objects); the current values are the Phase 7b push target and a placeholder."""
    w_max: float = 0.080            # largest opening (m)
    b_f: float = 0.020              # finger width (m)
    h_f: float = 0.010              # fingertip thickness (m): vertical clearance a finger needs under an object
    l_c: float = 0.020              # contact depth the fingers need (m) = overhang_grip of the edge slide (Phase 7b sweep)
    h_min: float = 0.015            # lowest graspable edge height for a direct pinch (m), PLACEHOLDER until 9.3


@dataclass
class SceneFeatures:
    """Measurable scene description (formulation §1). Fields a perception mode cannot yet provide stay None (= unknown)."""
    shape: str                      # box | disk (9.1 adds cylinder)
    cross_section: str              # flat | cylinder | irregular
    pose: str                       # lying | upright | tilted
    L: float                        # longest horizontal extent (m)
    W: float                        # shortest horizontal extent (m)
    t: float                        # thickness (m)
    h_e: float                      # reachable edge height above the support (m); a lying flat object: its thickness
    pos: tuple                      # centre (world, m)
    yaw: float
    d_edge: float                   # centre to the free (+y) table edge (m)
    back_extent: float              # centre to the rearmost (-y) point (m): sets the edge-slide pusher start
    edge_y: float
    edge_blocked: bool | None = None    # an obstacle between the object and the free edge (None: not measured yet, 9.2)
    walls: list | None = None           # [dict(dist, height)] (None: not measured yet, 9.2)
    clearance: float | None = None      # free space around the object c_i (m) (None: not measured yet, 9.2)
    env_type: str | None = None         # open_table | drawer | holder | clutter (VLM, 9.7)
    source: str = ""                    # perception mode the features came from

    def to_dict(self) -> dict:
        d = asdict(self)
        d["pos"] = [float(v) for v in self.pos]
        return d


def features_from_state(s, source: str = "") -> SceneFeatures:
    """ObjectState (any perception mode) -> SceneFeatures. Phase 8 objects lie flat on the table."""
    if s.shape == "disk":
        L = W = 2 * float(s.size[0])
    else:
        L, W = 2 * float(max(s.size)), 2 * float(min(s.size))
    return SceneFeatures(shape=s.shape, cross_section="flat", pose="lying", L=L, W=W, t=float(s.thickness), h_e=float(s.thickness),
                         pos=tuple(float(v) for v in s.pos), yaw=float(s.yaw), d_edge=float(s.edge_distance),
                         back_extent=float(s.back_extent()), edge_y=float(s.edge_y), source=source)


def probe_features(ctx, seed: int = 0) -> SceneFeatures:
    """Measure the scene once WITHOUT touching the executor's state: a separate rng and no write to ctx._state / ctx._full_px, so a
    skill run after the probe behaves exactly as without it (checked by the 9.0 regression)."""
    from ..perception.depth import PerceptionError
    from ..perception.state import oracle_state
    mode = ctx.cfg.ablation.perception
    if mode == "oracle":
        return features_from_state(oracle_state(ctx.env), "oracle")
    saved = ctx.rng
    ctx.rng = np.random.default_rng([seed, 9])
    try:
        for k in range(5):
            try:
                s = ctx._perceive()
                break
            except PerceptionError:
                if k == 4:
                    raise
    finally:
        ctx.rng = saved
    src = mode if mode != "stereo" else ctx.cfg.perception.stereo_method
    return features_from_state(s, src)


@dataclass
class Applicability:
    ok: bool
    reasons: list = field(default_factory=list)      # failed conditions (empty when ok)
    margins: dict = field(default_factory=dict)      # condition -> slack (m); negative = violated


class Skill:
    """Base class. Subclasses set `name`, `description`, and implement `applicable`, `overrides`, `phases`; `recovery` is the
    closed-loop RecoverySpec (None: the skill runs without correction)."""
    name = ""
    description = ""
    recovery = None

    def applicable(self, f: SceneFeatures, g: GripperSpec, cfg) -> Applicability:
        raise NotImplementedError

    def overrides(self, f: SceneFeatures | None, cfg) -> list[str]:
        """Config overrides (`section.key=value`) the skill runs with; computed from the geometry where needed."""
        return []

    def phases(self) -> list:
        """[(state name, primitive generator fn(ctx)), ...] for StrategyFSM."""
        raise NotImplementedError

    def configure(self, cfg, f: SceneFeatures | None = None) -> None:
        from ..config import _parse_override
        for o in self.overrides(f, cfg):
            for sec, d in _parse_override(o).items():
                for k, v in d.items():
                    setattr(getattr(cfg, sec), k, v)

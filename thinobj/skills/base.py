"""Phase 9: skill interface (docs/faz9_yol_haritasi.md, "İnce Nesne Kavrama Beceri Tabanlı Formülasyon.md").

A skill = an applicability condition phi_k(scene features), parameters computed from the geometry (config overrides), a phase list
for the state machine and a recovery spec for the closed loop. The selector (9.7) only chooses among applicable skills."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field

import numpy as np


@dataclass(frozen=True)
class GripperSpec:
    """Panda hand constants. h_min is calibrated in simulation (9.3, docs/faz9_notlar.md): skill A forced on thinner and thinner objects,
    20 episodes per cell. Flat edges (books, disks, 30 mm strips): 7 mm 60/60, 5 mm 49/60, 3 mm 40/60, 2 mm 17/60. Round rods: 2 mm 20/20,
    1 mm 0/20. The fingertips slide over a low flat edge (the failed grasps close to ~3 mm on nothing); a rod is caught above its axis.
    l_c is still the Phase 7b push target (not re-measured).
    9.8: short flat objects are pinched much lower: the fingers close over the whole object (coins, small cards). A forced with SGBM and
    the closed loop: 3 mm and length <= 50 mm 60/60; 2 mm and length < 30 mm 27/30, 30-50 mm ~50%, longer ~25%. `h_min_short` holds
    (largest length, h_min) steps; the thresholds sit 0.2 mm under the measured thickness (SGBM thickness sigma ~0.1 mm)."""
    w_max: float = 0.080            # largest opening (m)
    b_f: float = 0.020              # finger width (m)
    h_f: float = 0.010              # fingertip thickness (m): vertical clearance a finger needs under an object
    l_c: float = 0.020              # contact depth the fingers need (m) = overhang_grip of the edge slide (Phase 7b sweep)
    h_min_flat: float = 0.007       # lowest graspable flat edge for a direct pinch (m): 100% from 7 mm
    h_min_round: float = 0.002      # lowest graspable round object (diameter, m)
    h_min_short: tuple = ((0.030, 0.0018), (0.050, 0.0028))   # flat and short: (length <= L, h_min); 2 mm below 30 mm, 3 mm up to 50 mm

    def h_min(self, cross_section: str = "flat", length: float | None = None) -> float:
        if cross_section == "cylinder":
            return self.h_min_round
        if length is not None:
            for L, h in self.h_min_short:
                if length <= L:
                    return h
        return self.h_min_flat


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
    extra: dict = field(default_factory=dict)   # shape-specific: short_axis (box), rim_radius / rim_t (plate), axis (pen)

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
    extra = {"short_axis": "x" if s.size[0] <= s.size[-1] else "y"} if s.shape == "box" else {}
    return SceneFeatures(shape=s.shape, cross_section="flat", pose="lying", L=L, W=W, t=float(s.thickness), h_e=float(s.thickness),
                         pos=tuple(float(v) for v in s.pos), yaw=float(s.yaw), d_edge=float(s.edge_distance),
                         back_extent=float(s.back_extent()), edge_y=float(s.edge_y), source=source, extra=extra)


def sim_features(env) -> SceneFeatures:
    """Ground-truth scene features from the simulator (every shape and the fixtures). Used as the `oracle` perception mode and as the
    reference of the 9.2 perception evaluation."""
    from robosuite.utils import transform_utils as T
    info, bid = env.obj_info, env.cube_body_id
    pos = env.sim.data.body_xpos[bid].copy()
    R = T.quat2mat(T.convert_quat(env.sim.data.body_xquat[bid].copy(), to="xyzw"))
    yaw = float(np.arctan2(R[1, 0], R[0, 0]))
    edge_y = float(env.table_full_size[1] / 2)
    c = env.thin
    if info["shape"] in ("box", "disk"):
        from ..perception.state import oracle_state
        f = features_from_state(oracle_state(env), "sim")
    elif info["shape"] == "pen":
        upright = info["pose"] == "upright"
        axis = R[:, 2] if upright else R[:, 1]
        L, W = info["length"], info["thickness"]
        back = abs(axis[1]) * L / 2 + W / 2 if not upright else W / 2
        h_e = info["h_e"]
        extra = {"axis": [float(v) for v in axis]}
        if upright:                                          # measured on the settled pose: top of the pen above the rim
            ax = axis if axis[2] > 0 else -axis
            top = pos[2] + ax[2] * L / 2 + (W / 2) * np.sqrt(max(0.0, 1 - ax[2] ** 2))
            h_e = float(top - env.table_z - c.holder_height)
            extra["tilt_deg"] = float(np.degrees(np.arccos(np.clip(ax[2], -1, 1))))
            extra["axis"] = [float(v) for v in ax]
            extra["top"] = [float(v) for v in pos + ax * L / 2]          # tip on the axis
        f = SceneFeatures(shape="pen", cross_section="cylinder", pose=info["pose"], L=float(L), W=float(W), t=float(W), h_e=float(h_e),
                          pos=tuple(float(v) for v in pos), yaw=yaw, d_edge=float(edge_y - pos[1]), back_extent=float(back),
                          edge_y=edge_y, source="sim", extra=extra)
    else:
        rim_t = info["rim_t"]
        f = SceneFeatures(shape="plate", cross_section="flat", pose="lying", L=2 * info["radius"], W=2 * info["radius"],
                          t=float(info["thickness"]), h_e=float(info["h_e"]), pos=tuple(float(v) for v in pos), yaw=yaw,
                          d_edge=float(edge_y - pos[1]), back_extent=float(info["radius"]), edge_y=edge_y, source="sim",
                          extra={"rim_radius": info["radius"] - rim_t / 2, "rim_t": rim_t, "rim_height": info["rim_height"],
                                 "plate_radius": info["radius"], "rim_slope": float(np.deg2rad(info["rim_slope_deg"])),
                                 "lip_gap": info["lip_gap"]})
    # fixtures
    walls, blocked, clear = [], False, None
    if c.scenario == "holder":
        hc = env.holder_center
        f.extra["holder"] = dict(center=(float(hc[0]), float(hc[1])), radius=c.holder_inner_radius + c.holder_wall,
                                 height=c.holder_height)
        walls.append(dict(name="holder", dist=c.holder_inner_radius + c.holder_wall, height=c.holder_height))
    else:
        for name, w in getattr(env, "wall_info", {}).items():
            p_, s_ = np.array(w["pos"]), np.array(w["size"])
            # nearest point of the wall box (xy) to the object centre
            q = np.clip(np.array(f.pos[:2]), p_[:2] - s_[:2], p_[:2] + s_[:2])
            d = float(np.hypot(*(q - np.array(f.pos[:2]))))
            walls.append(dict(name=name, dist=d, height=float(2 * s_[2])))
            if p_[1] > f.pos[1] and abs(q[0] - f.pos[0]) < f.L / 2 and name == "wall_front":
                blocked = True
            clear = d - f.L / 2 if clear is None else min(clear, d - f.L / 2)
    f.walls, f.edge_blocked, f.clearance = walls, blocked, (None if clear is None else float(clear))
    return f


def depth_cfg(cfg):
    """The DepthCfg the executor's perception uses (control.fsm.Ctx._perceive), for the scene probe."""
    from ..perception.depth import DepthCfg
    pc = cfg.perception
    src = {"stereo": pc.stereo_method, "noisy_depth": "noisy"}[cfg.ablation.perception]
    return DepthCfg(width=pc.width, height=pc.height, sigma_disp_px=pc.sigma_disp_px, dropout=pc.dropout, source=src,
                    stereo_block=pc.stereo_block, stereo_mode=pc.stereo_mode, light=pc.light, cam_noise=pc.cam_noise, glare=pc.glare,
                    blur_px=pc.blur_px, mask_source=pc.mask_source, seg_weights=pc.seg_weights)


def probe_features(ctx, seed: int = 0) -> SceneFeatures:
    """Measure the scene once WITHOUT touching the executor's state: a separate rng and no write to ctx._state / ctx._full_px, so a
    skill run after the probe behaves exactly as without it (checked by the 9.0 regression).
    oracle -> the simulator's features. Otherwise the 9.2 scene perception (thinobj/perception/scene.py: object class and geometry,
    holder, walls, edge_blocked, clearance). For a box / disk seen by the side pair, the object fields come from the Phase 3-8 estimator
    (perceive_depth: slightly better position, 0.6 vs 0.8 mm median for books with SGBM, and the one validated end to end in Phase 8 and
    the 9.3 selection run); the fixture fields stay from the scene perception."""
    from dataclasses import replace
    from ..perception.depth import PerceptionError, perceive_depth
    from ..perception.scene import scene_features
    cfg = ctx.cfg
    if cfg.ablation.perception == "oracle":
        return sim_features(ctx.env)
    c = depth_cfg(cfg)
    src = c.source
    for k in range(5):
        try:
            f = scene_features(ctx.env, c, np.random.default_rng([seed, 9, k]), src)
            break
        except PerceptionError:
            if k == 4:
                raise
    if f.shape in ("box", "disk") and f.extra.get("camera") == c.camera:
        for k in range(5):
            try:
                o = features_from_state(perceive_depth(ctx.env, c, np.random.default_rng([seed, 9, 100 + k])), src)
                break
            except PerceptionError:
                if k == 4:
                    return f
        f = replace(o, edge_blocked=f.edge_blocked, walls=f.walls, clearance=f.clearance, extra={**f.extra, **o.extra})
    return f


def grasp_offset(ctx) -> np.ndarray:
    """9.6: a deliberate grasp-point error (world, m) the evaluation injects on the first attempt (ctx.grasp_offset); zero otherwise."""
    off = getattr(ctx, "grasp_offset", None)
    return np.zeros(3) if off is None else np.asarray(off, float)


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

    def executable(self, f: SceneFeatures) -> bool:
        """Whether the skill can run at all on this scene (the features its motions need exist). Weaker than `applicable`: a forced run
        of an executable but inapplicable skill shows how it fails (9.7 scene x skill matrix)."""
        return True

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

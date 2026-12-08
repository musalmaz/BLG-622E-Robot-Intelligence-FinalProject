"""YAML tabanli ayar sistemi ve ablasyon anahtarlari."""
from __future__ import annotations

import copy
from dataclasses import MISSING, asdict, dataclass, field, is_dataclass
from pathlib import Path

import yaml

# Ablasyon anahtarlari icin gecerli degerler
CHOICES = {
    "perception": ("oracle", "noisy_depth", "stereo"),
    "monitor": ("none", "rule", "learned"),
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
                raise ValueError(f"ablation.{k}={v!r} invalid; allowed: {allowed}")
        for k in ("recovery_on", "use_torque", "use_gripper_width"):
            if not isinstance(getattr(self, k), bool):
                raise ValueError(f"ablation.{k} must be bool")


@dataclass
class ThinCfg:
    """ThinLift gorevi: ince nesne, sahne ve rastgelelik ayarlari (SI birimleri, kalinlik mm)."""
    shape: str = "box"                 # box | disk | random
    thickness_mm: float = 5.0          # 2 | 5 | 10
    box_half_xy: list = field(default_factory=lambda: [0.030, 0.020])   # kutu yari kenarlari (m)
    disk_radius: float = 0.030         # disk yaricapi (m)
    # deformable sheet (shape=box only): > 0 replaces the rigid box by bend_segments slats joined by hinges about x with this bending
    # stiffness (N m/rad per joint); same size, mass and friction. 1e-4 ~ paper, 1e-3 thin card, 1e-2 thick card, 1e-1 ~ rigid.
    bend_stiffness: float = 0.0
    bend_segments: int = 9
    # cloth (thinobj/env/cloth.py): a flexcomp textile sheet on the table instead of the rigid object (which is parked off the table)
    cloth: bool = False
    cloth_count: int = 15                                                 # grid vertices per side
    cloth_size: float = 0.168                                             # side length (m)
    cloth_mass: float = 0.02                                              # kg (a thin dish cloth)
    cloth_radius: float = 0.0015                                          # half thickness (m)
    cloth_friction: float = 0.3
    cloth_solref: list = field(default_factory=lambda: [-200000.0, -450.0])  # finger contact: direct stiffness / damping (mass independent)
    cloth_solimp: list = field(default_factory=lambda: [0.99, 0.99, 0.001])    # cloth contacts (fingers, table, layers)
    cloth_armature: float = 0.001                                         # added inertia per vertex axis (kg), no weight: stability
    cloth_young: float = 3.0e4                                            # bending only: E t^3 / 12 = 8e-6 N m
    cloth_bend_thickness: float = 0.0015
    cloth_solver_iterations: int = 300
    cloth_center: list = field(default_factory=lambda: [0.0, 0.12])       # nominal centre (x, y) (m); y 0.20 overhung the +y edge
    cloth_xy_jitter: list = field(default_factory=lambda: [0.05, 0.02])   # uniform +- offset of the centre (m)
    cloth_yaw_deg: float = 30.0                                           # uniform +- yaw (deg)
    cloth_fold: bool = False                                              # start folded along a random line (turns the cloth's self-collision on)
    cloth_hidden: bool = False                                            # the rigid object lies under the cloth (else parked far away)
    cloth_pad_friction: float = 0.0                                       # > 0: friction of the fingers on the cloth (0: robosuite's 1-2)
    cloth_rgba: list = field(default_factory=lambda: [0.20, 0.45, 0.75, 1.0])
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
    table_height: float = 0.8          # masa ustu z (m); robot tabani z=0.912 sabit
    robot_base_z: float = 0.912        # tabanin dunya z'si (Panda kolu yatay kavrama icin masadan ~0.6 m asagida olmali)
    home_q: list = field(default_factory=list)  # bos: robosuite varsayilani; doluysa baslangic eklem acilari (7)
    robot_base_xy: list = field(default_factory=lambda: [-0.56, 0.0])  # robot tabani (dunya, m)
    robot_yaw_deg: float = 0.0         # tabanin z donusu (0: +x'e bakar)
    object_texture: bool = True        # nesne ust yuzune doku (stereo icin); yalniz gorunum
    table_texture: bool = True         # stereo icin dokulu masa
    table_style: str = "wood"          # noise (gurultu dokusu) | wood (koyu ahsap, FlatLab videosundaki gibi)
    object_style: str = "book"         # plain | book (FlatLab Book1-5) | flatlab (havuzdan herhangi bir FlatLab nesnesi); yalniz KUTU sekli, gorsel; carpisma kutu kalir
    book_half_xy: list = field(default_factory=lambda: [0.034, 0.042])    # object_style=book: yari kenarlar (x, y; en-boy 0.8). daha buyuk kitaplarda itici baslangic noktasi kolun menzilini asti
    object_pool: list = field(default_factory=list)   # object_style=flatlab: varlik adlari ('Book3', 'Magazine/Magazine2'); bos = hepsi
    knife_yaw_limit_deg: float = 55.0  # Knife assets (pools.KNIFE): long axis within +-this of the push direction (kenara paralel yatan bicak kavranamaz)
    book_id: int = 0                   # 0 = her bolumde rastgele, 1-5 = FlatLab Book1-5
    # Cift RGB kamera (stereo): paralel eksenli, baseline metre
    stereo_baseline: float = 0.12
    stereo_pos: list = field(default_factory=lambda: [0.35, 0.10, 1.30])  # cift merkezi (dunya)
    stereo_target: list = field(default_factory=lambda: [0.02, 0.15, 0.80])
    stereo_fovy: float = 45.0
    # Phase 9.2: optional second (overhead) stereo pair `stereo_top_left/right`; the side pair cannot see into a drawer. The perception
    # uses whichever pair sees more of the object. Off by default (the Phase 8 scenes keep their model unchanged).
    stereo_top: bool = False
    stereo_top_pos: list = field(default_factory=lambda: [0.0, 0.10, 1.35])
    stereo_top_target: list = field(default_factory=lambda: [0.0, 0.21, 0.80])
    # Faz 8: DexDiff benzeri senaryolar (yaklasik; docs/faz8_dexdiff_notlar.md). empty = varsayilan sahne (duvar yok)
    scenario: str = "empty"            # empty | basic (arkada tek duvar) | broad (kenar uzak) | surround (arka + iki yan duvar, onu acik)
    wall_height: float = 0.03          # duvar yuksekligi (m): nesneden (<=10 mm) yuksek, elin altinda
    wall_thick: float = 0.01
    wall_gap: list = field(default_factory=lambda: [0.07, 0.10])   # nesnenin cevrel arka ucu ile duvarin ic yuzu arasi (m)
    surround_half_width: float = 0.075   # yan duvarlarin nesne merkezine yatay uzakligi (en az cevrel yaricap + 1,5 cm)
    surround_front_margin: float = 0.03  # yan duvarlar masa kenarindan bu kadar once biter (parmaklar girebilsin)
    broad_pusher_y_min: float = 0.14   # broad: pusher start y lower bound (m); below ~0.13 the elbow joint saturates (no contact, fail:push)
    broad_band: float = 0.02
    # Phase 9.1: skill scenes (docs/faz9_yol_haritasi.md). shape=pen: thickness_mm is the diameter; shape=plate: the base thickness
    pen_half_len: float = 0.070        # pen half length (m), scaled by the size scale
    # service plate (data/service_plate.jpg): foot ring, flat well, rim rising to a lip that hangs above the table
    plate_radius: float = 0.10         # plate radius (m), scaled by the size scale (17-23 cm plates)
    plate_rim_height: list = field(default_factory=lambda: [0.022, 0.028])   # lip top above the table (m)
    plate_rim_thick: float = 0.003     # rim / lip thickness (m)
    plate_mass_range: list = field(default_factory=lambda: [0.10, 0.25])     # kg (light melamine to a light ceramic plate)
    # gripper finger position gain (N/m); 0 = robosuite's 1000. Each finger pushes kp * (distance to closed), capped at 20 N: on a
    # 3 mm lip that is ~1.6 N, too little for a 100-250 g plate held at its rim (a real Franka hand grips with ~70 N). 20000 reaches the
    # 20 N cap after 1 mm of squeeze (40 N total). Used by the plate and pen-holder scenes; the other scenes keep the default.
    gripper_kp: float = 0.0
    plate_edge_gap: list = field(default_factory=lambda: [0.003, 0.012])     # near lip to the free table edge (m)
    holder_inner_radius: float = 0.022  # scenario=holder: pen holder (ring of boxes), inner radius (m)
    holder_height: float = 0.09         # holder rim above the table (m): a 14 cm pen sticks out ~5 cm
    holder_wall: float = 0.004
    drawer_wall_height: float = 0.06    # scenario=drawer: 4 walls; >= L sin(theta*) + delta for the wall lean (formulation §2.D)
    drawer_gap: list = field(default_factory=lambda: [0.01, 0.04])  # object circumradius to each wall's inner face (m)
    drawer_gap_front: list = field(default_factory=list)  # front (robot-side) wall gap (m); empty = drawer_gap. A far front wall lets a
                                                          # pitched hand reach in over it (wide_drawer scene)
    # Phase 10: language-commanded scenes. `distractors` extra objects (kinds from distractor_kinds, coloured) are placed beside the
    # target, outside its x corridor (target radius + distractor radius + distractor_gap), so they never block the target's skill. They
    # are sampled from a separate rng stream ([seed, 77]): the target is the same as in the scene without distractors at the same seed.
    # With distractors > 0 the target gets a colour tint too, and a wide overhead stereo pair `stereo_wide_left/right` is added.
    distractors: int = 0
    distractor_kinds: list = field(default_factory=lambda: ["book", "pen", "coin", "card", "plate"])
    distractor_gap: float = 0.03
    wide_pos: list = field(default_factory=lambda: [0.0, -0.03, 1.45])
    wide_target: list = field(default_factory=lambda: [0.0, 0.02, 0.80])
    wide_fovy: float = 62.0
    drawer_gap_x: list = field(default_factory=list)    # left / right walls (m); empty = drawer_gap. 9.5: the Panda hand body (6 x 21 cm)
                                                        # only reaches the drawer floor if the drawer is wider than the hand           # broad: width of the centre-to-edge distance band (m), placed at the farthest reachable end


@dataclass
class ControlCfg:
    """Primitifler, durum makinesi ve guvenlik katmani ayarlari (SI)."""
    strategy: str = "slide_pinch"      # slide_pinch (Faz 2'de eklenen digerleri: tilt_insert)
    kp: float = 10.0                   # konum P kazanci (1/s -> eylem)
    kr: float = 3.0                    # yonelim P kazanci
    rot_speed: float = 0.25            # yonelim eylem siniri (0-1; 1 = 0.5 rad/adim)
    pos_tol: float = 0.003
    rot_tol: float = 0.04
    push_speed: float = 0.2            # itme sirasinda eylem siniri (0-1)
    push_step: float = 0.004           # itme: adim basina hedef ilerlemesi (m), 0.08 m/s
    transit_dz: float = 0.04           # masa uzerinde yanal hareket yuksekligi (uc islevci, masadan, m)
    rot_dz: float = 0.15               # masa disinda yonelim degistirme yuksekligi (masadan, m)
    push_height: float = 0.0099        # itme: uc islevci z = masa + bu
    overhang_mode: str = "fixed"       # fixed | adaptive | feedback (Faz 7b: hedef = min(overhang_grip, agirlik merkezi siniri))
    overhang_target: float = 0.014     # fixed: nesnenin masa kenarindan tasma hedefi (m)
    overhang_min: float = 0.010        # adaptive: gripper'in kavrayabilmesi icin asgari tasma (m)
    overhang_grip: float = 0.020       # feedback: kavramaya yetecek tasma (m). 20 mm: Faz 7b taramasi + dogrulama (gurultulu derinlik, SGBM, FFS; docs/faz7_notlar.md). Eski deger 0.014
    overhang_frac: float = 0.5         # adaptive: hedef = frac * (agirlik merkezinden en uc noktaya mesafe)
    push_retries: int = 4              # algi modu: itme sonrasi dogrulama basarisizsa en fazla bu kadar yeniden it
    push_min_travel: float = 0.015         # it-bak: her itmede iticinin en az ilerleyecegi yol (m)
    push_follow_offset_thin: float = 0.007 # it-bak: ince nesnede (nesne merkezi y - itici y); itici ustten surtunerek tasir (sd ~5 mm). Kalinda: back_extent + temas payi
    thin_threshold: float = 0.0025         # ince/kalin itme modu ayrimi (m), olculen kalinlik uzerinde. ince mod (ustten surterek tasima) yalniz ~2 mm icin calisir; 3 mm'de nesneyi sikistirip masadan firlatir (izleme: docs/faz7_notlar.md). Eski deger 0.0035 idi
    push_gain: float = 0.9             # it-bak: kalan tasmanin bu orani kadar ilerle (asiri itmeyi onler)
    verify_frac: float = 0.8           # dogrulamada olculen tasma >= verify_frac * hedef olmali
    overhang_max_com: float = 0.002    # agirlik merkezi kenarin bu kadar iceride kalmali
    open_loop: bool = False            # Faz 8 baseline: algi yalniz basta bir kez; itme sonrasi yeniden olcme/dogrulama/yeniden itme yok, nesne konumu iticiden kestirilir, kavrama kontrolu yok (algi modlarinda; oracle'da anlamsiz)
    pad_tcp_offset: float = 0.009      # pinch: uc islevci y = kenar + bu
    close_steps: int = 25
    lift_height: float = 0.12          # kavrama sonrasi kaldirma yuksekligi (uc islevci, m)
    hold_steps: int = 50               # kaldirdiktan sonra tutma (2.5 s)
    state_timeout: int = 150           # durum basina adim siniri
    f_table_max: float = 40.0          # N: robot-masa temas kuvveti sinirinde dur
    f_link_max: float = 80.0           # N: robot-herhangi temas kuvveti siniri
    max_retries: int = 0


@dataclass
class PerturbCfg:
    """Faz 4: hata verisi icin kontrolu BILEREK bozma (varsayilanlar = bozma yok, davranis degismez)."""
    push_dx: float = 0.0               # itici x ofseti (m): nesne merkezinden yana kayik itme -> donme
    push_dz: float = 0.0               # itici yukseklik ofseti (m): nesnenin ustunden gecme -> temas yok
    push_speed_scale: float = 1.0      # itme hizi carpani (adim basina ilerleme ve eylem siniri)
    push_extra: float = 0.0            # hedef tasmanin otesinde ek itme (m) -> asiri tasma
    pinch_dx: float = 0.0              # kavrama x ofseti (m)
    pinch_dy: float = 0.0              # parmak sokma derinligi ofseti (m); + = daha sig
    pinch_dz: float = 0.0              # kavrama yuksekligi ofseti (m)
    grip_cmd: float = 1.0              # kapatma komutu buyuklugu (1 = tam kapat; kucuk = zayif tutus)
    lift_speed: float = 1.0            # kaldirma hizi carpani


@dataclass
class RecoveryCfg:
    """Phase 6: closed-loop correction (used when ablation.recovery_on; the monitor is chosen by ablation.monitor)."""
    confirm: int = 5                   # steps the same failure class must be predicted before the alarm acts
    max_per_type: int = 2              # correction attempts per failure type
    max_total: int = 4                 # correction attempts per episode
    replans: int = 1                   # full restarts (all execution parameters nominal) once the budget is spent
    cooldown: int = 30                 # steps after a correction during which alarms are ignored
    model: str = "data/monitor/gru.pt" # ablation.monitor=learned: weights
    gate_stale: int = 5
    abort_on_overshoot: bool = False   # monitor `overshoot` alarm ends the episode (default: only flag it; a false alarm would kill a success)


@dataclass
class PlannerCfg:
    """Phase 7: high-level planner (ablation.planner = rule | vlm)."""
    mode: str = "library"              # library (3 named strategies) | frac (continuous overhang fraction)
    backend: str = "ollama"            # ollama (local, no key) | anthropic (ANTHROPIC_API_KEY)
    model: str = "gemma3:latest"       # ollama: gemma3:latest | qwen2.5vl:3b ; anthropic: claude-sonnet-5-5
    ollama_gpu_layers: int = 0         # 0 = CPU only (the simulator uses the 4 GB GPU); None = Ollama default
    use_image: bool = True             # send the scene image; false = measurements only
    cache_dir: str = "results/faz7/vlm_cache"
    timeout: float = 30.0
    replan_on_failure: bool = True     # the closed-loop `replan` asks the planner for a (possibly different) strategy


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
    camera_obs: bool = True            # False: adim basina kamera gozlemi render edilmez (algi kendi render'ini alir)


@dataclass
class PerceptionCfg:
    """ablation.perception != oracle iken kullanilir (noisy_depth | stereo)."""
    sigma_disp_px: float = 0.25        # stereo disparite belirsizligi (px): sigma_z = z^2/(f B) sigma_d
    dropout: float = 0.0               # gecersiz piksel orani
    push_contact_gap: float = 0.0087   # itici yuzu ile nesne arka kenari arasi temas mesafesi (m, oracle ile olculdu)
    refresh_every: int = 5             # itme dongusunde algiyi kac adimda bir yenile
    stereo_method: str = "sgbm"        # perception=stereo: sgbm | ffs (Fast-FoundationStereo, ayri surec)
    stereo_block: int = 3              # perception=stereo: SGBM blok boyutu (3: en dusuk kalinlik hatasi)
    stereo_mode: str = "3way"          # 3way (hizli) | hh (dogruluk)
    mask_source: str = "sim"           # sim | rgb (egitilmis U-Net, data/seg_flatlab/segnet.pt)
    seg_weights: str = "data/seg_flatlab/segnet.pt"   # mask_source=rgb: U-Net agirliklari
    light: float = 1.0                 # zor sahne: isik carpani
    cam_noise: float = 0.0             # zor sahne: kamera gurultusu (8-bit)
    glare: float = 0.0                 # zor sahne: parlama
    blur_px: float = 0.0               # zor sahne: odak disi
    width: int = 640
    height: int = 480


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
    control: ControlCfg = field(default_factory=ControlCfg)
    ablation: AblationCfg = field(default_factory=AblationCfg)
    perception: PerceptionCfg = field(default_factory=PerceptionCfg)
    perturb: PerturbCfg = field(default_factory=PerturbCfg)
    recovery: RecoveryCfg = field(default_factory=RecoveryCfg)
    planner: PlannerCfg = field(default_factory=PlannerCfg)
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
        raise KeyError(f"{cls.__name__}: unknown key(s) {sorted(unknown)}")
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
        raise ValueError(f"override must have the form 'key=value': {s!r}")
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

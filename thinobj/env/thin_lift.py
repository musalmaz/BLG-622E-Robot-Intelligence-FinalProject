"""ThinLift: robosuite Lift'ten turetilmis ince nesne (2/5/10 mm) kaldirma gorevi."""
from __future__ import annotations

from pathlib import Path

import numpy as np
from robosuite.environments.manipulation.lift import Lift
from robosuite.models.arenas import TableArena
from robosuite.models.objects import BoxObject, CylinderObject
from robosuite.models.tasks import ManipulationTask
from robosuite.utils.observables import Observable, sensor
from robosuite.utils.placement_samplers import UniformRandomSampler
from robosuite.utils import transform_utils as T

ASSET_DIR = Path(__file__).parent / "assets"
NOT_IN_DEFAULT_POOL = {"Knife"}


def asset_dir(name: str) -> Path:
    """'Book3' -> assets/books/Book3 ; 'Magazine/Magazine2' -> assets/flatlab/Magazine/Magazine2."""
    return ASSET_DIR / "books" / name if "/" not in name else ASSET_DIR / "flatlab" / name


def load_manifest(name: str) -> dict:
    import json
    return json.load(open(asset_dir(name) / "manifest.json"))


def asset_pool(names) -> list:
    """Explicit list of asset names, or (empty) every converted asset: Book1-5 + assets/flatlab/<Category>/<Name>.
    Categories in NOT_IN_DEFAULT_POOL (procedural extras such as Knife) are only used when named explicitly."""
    if names:
        return list(names)
    books = sorted(p.name for p in (ASSET_DIR / "books").glob("Book*"))
    flat = sorted(f"{p.parent.name}/{p.name}" for p in (ASSET_DIR / "flatlab").glob("*/*")
                  if (p / "manifest.json").exists() and p.parent.name not in NOT_IN_DEFAULT_POOL)
    return books + flat


def _noise_texture(path: Path, size: int = 1024, seed: int = 0) -> Path:
    """Stereo eslestirme icin yuksek frekansli, tekrarsiz doku (deterministik)."""
    if path.exists():
        return path
    from PIL import Image
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    img = np.zeros((size, size, 3))
    for sigma, w in ((1.0, 0.5), (3.0, 0.35), (10.0, 0.15)):  # cok olcekli gurultu
        n = gaussian_filter(rng.random((size, size, 3)), sigma=(sigma, sigma, 0), mode="wrap")
        n = (n - n.min()) / (n.max() - n.min())
        img += w * n
    img = (img - img.min()) / (img.max() - img.min())
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((img * 255).astype(np.uint8)).save(path)
    return path


def _wood_texture(path: Path, size: int = 1024, seed: int = 3) -> Path:
    """Koyu ceviz ahsap: damar boyuna uzamis gurultu + halkalar + ince tane (stereo icin yuksek frekans da var)."""
    if path.exists():
        return path
    from PIL import Image
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size] / size

    def stretched(sy, sx):
        n = gaussian_filter(rng.random((size, size)), sigma=(sy, sx), mode="wrap")
        return (n - n.min()) / (n.max() - n.min())

    warp = stretched(40, 120)                               # yavas dalgalanma: damarlar hafifce kivrilir
    rings = 0.5 + 0.5 * np.sin(2 * np.pi * (yy * 14 + 0.5 * warp + 0.15 * stretched(3, 60)))
    grain = 0.6 * stretched(0.7, 60) + 0.4 * stretched(1.5, 150)   # x boyunca uzun ince damar
    fine = rng.random((size, size))
    v = 0.25 * rings + 0.60 * grain + 0.15 * fine
    v = (v - v.min()) / (v.max() - v.min())
    dark, light = np.array([0.13, 0.075, 0.05]), np.array([0.26, 0.15, 0.095])
    img = dark + (light - dark) * v[..., None]
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((img * 255).astype(np.uint8)).save(path)
    return path


def look_at_quat(pos, target, up=(0, 0, 1)):
    """MuJoCo kamera quat'i (w,x,y,z). Kamera -z'ye bakar, +y yukaridir."""
    f = np.asarray(target, float) - np.asarray(pos, float)
    f /= np.linalg.norm(f)
    right = np.cross(f, up); right /= np.linalg.norm(right)
    cam_up = np.cross(right, f)
    R = np.stack([right, cam_up, -f], axis=1)  # sutunlar = kamera eksenleri
    q = T.mat2quat(R)  # xyzw
    return np.array([q[3], q[0], q[1], q[2]]), right


class ThinLift(Lift):
    """Ince kutu/disk nesnesi, +y kenari duvarsiz masa, stereo kamera cifti.

    Her `reset()`te (hard_reset) nesne boyutu/kutlesi/surtunmesi/pozu `self.rng`den
    yeniden orneklenir. Tekrarlanabilirlik icin `reseed(seed)` cagirin.
    """

    def __init__(self, thin_cfg, **kwargs):
        self.thin = thin_cfg
        self.table_hold_steps = None
        self._air_counter = 0
        self.obj_info: dict = {}
        tf = (*thin_cfg.table_size, 0.05)
        kwargs.setdefault("table_full_size", tf)
        kwargs.setdefault("table_friction", (thin_cfg.table_friction, 5e-3, 1e-4))
        super().__init__(**kwargs)

    def reseed(self, seed: int) -> None:
        self.rng = np.random.default_rng(seed)

    # ------------------------------------------------------------------ model
    def _sample_object(self):
        c = self.thin
        rng = self.rng
        shape = c.shape if c.shape != "random" else rng.choice(["box", "disk"])
        t = c.thickness_mm * 1e-3
        k = rng.uniform(*c.size_scale_range)
        mass = rng.uniform(*c.mass_range)
        mu = rng.uniform(*c.friction_range)
        book = shape == "box" and c.object_style == "book"
        flat = shape == "box" and c.object_style == "flatlab"
        asset = None
        if flat:                                          # pick the asset first: its aspect ratio sets the box half sizes
            pool = asset_pool(c.object_pool)
            asset = pool[int(rng.integers(len(pool)))]
            sx_, sy_ = load_manifest(asset)["size"][:2]
            R = float(np.hypot(*c.book_half_xy))          # same circumradius as the book (keeps the pusher start in reach)
            half = np.array([sx_, sy_]) / np.hypot(sx_, sy_) * R
        if shape == "box":
            hx, hy = (half if flat else np.asarray(c.book_half_xy if book else c.box_half_xy)) * k
            size = [hx, hy, t / 2]
            vol = 8 * hx * hy * (t / 2)
            obj = BoxObject(name="thin", size=size, density=mass / vol,
                            friction=(mu, 5e-3, 1e-4), rgba=[0.9, 0.2, 0.2, 1],
                            solref=(0.002, 1.0), solimp=(0.95, 0.99, 0.0005), rng=rng)
            radius = float(np.hypot(hx, hy))
        else:
            r = c.disk_radius * k
            vol = np.pi * r * r * t
            obj = CylinderObject(name="thin", size=[r, t / 2], density=mass / vol,
                                 friction=(mu, 5e-3, 1e-4), rgba=[0.2, 0.4, 0.9, 1],
                                 solref=(0.002, 1.0), solimp=(0.95, 0.99, 0.0005), rng=rng)
            radius = float(r)
        if book:
            asset = f"Book{int(c.book_id) or int(rng.integers(1, 6))}"
        if asset:
            self._mesh_visual(obj, hx, hy, t, asset)
        elif c.object_texture:
            self._texture_object(obj)
        self.obj_info = dict(shape=shape, thickness=t, mass=float(mass), friction=float(mu),
                             scale=float(k), radius=radius, asset=asset or "")
        return obj

    @staticmethod
    def _texture_object(obj):
        """Nesnenin gorsel geom'una dokulu materyal ver (stereo eslestirme dokusuz yuzde calismaz).
        Yalniz gorunum: carpisma geom'u, kutle ve surtunme degismez; rgba dokuyla carpilir."""
        import xml.etree.ElementTree as ET
        tex_path = _noise_texture(ASSET_DIR / "object_noise.png", size=64, seed=1)
        ET.SubElement(obj.asset, "texture", name="tex", type="2d", file=str(tex_path))
        ET.SubElement(obj.asset, "material", name="mat", texture="tex", texrepeat="1 1", specular="0.1")
        for g in obj.get_obj().iter("geom"):
            if g.get("group") == "1":
                g.set("material", "mat")
                g.set("rgba", "1 1 1 1")

    @staticmethod
    def _mesh_visual(obj, hx, hy, t, asset):
        """Replace the box's visual geom with a FlatLab mesh (hidden box stays for collision/robosuite bookkeeping).
        The mesh (manifest size, xy-centred, z in [0, size_z]) is scaled linearly to the (2hx, 2hy, t) box. Collision geom, mass and
        friction are unchanged; the collision box is made transparent because the raw MuJoCo renderer also draws group 0 (z-fighting)."""
        import xml.etree.ElementTree as ET
        d = asset_dir(asset)
        man = load_manifest(asset)
        X, Y, Z = man["size"]
        sx, sy, sz = 2 * hx / X, 2 * hy / Y, t / Z
        root = obj.get_obj()
        for g in root.iter("geom"):
            if g.get("group") in ("0", "1"):
                if g.get("group") == "1":
                    g.set("group", "5")
                g.set("rgba", "0 0 0 0")
        for i, part in enumerate(man["parts"]):
            ET.SubElement(obj.asset, "mesh", name=f"fl_mesh{i}", file=str(d / part["obj"]), scale=f"{sx} {sy} {sz}", inertia="shell")
            attrs = dict(type="mesh", mesh=f"fl_mesh{i}", group="1", contype="0", conaffinity="0", density="0", pos=f"0 0 {-t / 2}")
            if part.get("texture"):
                ET.SubElement(obj.asset, "texture", name=f"fl_tex{i}", type="2d", file=str(d / part["texture"]))
                ET.SubElement(obj.asset, "material", name=f"fl_mat{i}", texture=f"fl_tex{i}", specular="0.15", shininess="0.2")
                attrs["material"] = f"fl_mat{i}"
            else:
                attrs["rgba"] = " ".join(str(x) for x in part["rgba"])
            ET.SubElement(root, "geom", **attrs)

    def _load_model(self):
        # ManipulationEnv._load_model: robot yukler (Lift'i atlayip dogrudan ust sinif)
        super(Lift, self)._load_model()
        c = self.thin
        dz = c.table_height - 0.8
        self.table_offset = np.array((0, 0, c.table_height))
        xpos = self.robots[0].robot_model.base_xpos_offset["table"](self.table_full_size[0])
        self.robots[0].robot_model.set_base_xpos(xpos)
        if list(c.robot_base_xy) != [-0.56, 0.0] or c.robot_yaw_deg or c.robot_base_z != 0.912:
            self.robots[0].robot_model.set_base_xpos([*c.robot_base_xy, c.robot_base_z - 0.912])
            self.robots[0].robot_model.set_base_ori([0, 0, np.deg2rad(c.robot_yaw_deg)])

        arena = TableArena(table_full_size=self.table_full_size, table_friction=self.table_friction,
                           table_offset=self.table_offset)
        arena.set_origin([0, 0, 0])
        if c.table_texture:
            self._texture_table(arena)
        self._add_walls(arena)

        # Stereo kamera cifti (paralel eksenler, baseline kadar ayrik)
        cam_pos = np.asarray(c.stereo_pos, float) + [0, 0, dz]
        cam_tgt = np.asarray(c.stereo_target, float) + [0, 0, dz]
        quat, right = look_at_quat(cam_pos, cam_tgt)
        half = c.stereo_baseline / 2
        for name, sgn in (("stereo_left", -1), ("stereo_right", 1)):
            arena.set_camera(name, cam_pos + sgn * half * right, quat,
                             camera_attribs={"fovy": str(c.stereo_fovy)})
        self.stereo_right_axis = right

        self.cube = self.thin_obj = self._sample_object()  # `cube` adi Lift ile uyum icin
        hy = self.table_full_size[1] / 2
        d0, d1 = c.edge_dist_range
        if self.obj_info["shape"] == "box" and c.object_style in ("book", "flatlab"):
            # the whole object must start on the table (centre-to-edge distance >= circumradius + margin). The pusher start
            # point (centre y - back extent - 2 cm) must stay inside the arm's reach (y >= ~0.15 m; seeds with 0.13 failed),
            # so d + radius <= edge_y - 0.02 - 0.15.
            r = self.obj_info["radius"]
            d0 = max(d0, r + 0.005)
            d1 = max(d0, min(d0 + 0.02, hy - 0.17 - r))
        if c.scenario == "broad":
            # farthest edge the arm can serve: pusher start (centre y - back extent - 2 cm) must stay at y >= broad_pusher_y_min
            # (the elbow joint saturates below ~0.13 m, the pusher then never touches the object; docs/faz8_dexdiff_notlar.md)
            r = self.obj_info["radius"]
            d1 = hy - c.broad_pusher_y_min - 0.02 - r
            d0 = max(d1 - c.broad_band, r + 0.005)
            d1 = max(d1, d0)
        rotation = (np.deg2rad(c.yaw_range_deg[0]), np.deg2rad(c.yaw_range_deg[1]))
        if self.obj_info["asset"].startswith("Knife"):
            # the long axis (mesh +y) may point towards or away from the edge, within +-knife_yaw_limit_deg. A knife lying parallel to
            # the edge cannot get the 14 mm overhang without its centre of mass passing the edge (push-then-pinch limitation, docs/knife_notlar.md)
            lim = np.deg2rad(c.knife_yaw_limit_deg)
            rotation = float(self.rng.choice([0.0, np.pi]) + self.rng.uniform(-lim, lim))
        self.placement_initializer = UniformRandomSampler(
            name="ObjectSampler", mujoco_objects=self.thin_obj,
            x_range=list(c.x_range), y_range=[hy - d1, hy - d0],
            rotation=rotation,
            rotation_axis="z", ensure_object_boundary_in_range=False, ensure_valid_placement=True,
            reference_pos=self.table_offset, z_offset=0.0005, rng=self.rng)
        self.model = ManipulationTask(mujoco_arena=arena,
                                      mujoco_robots=[r.robot_model for r in self.robots],
                                      mujoco_objects=self.thin_obj)

    WALLS = {"empty": (), "basic": ("wall_back",), "broad": (), "surround": ("wall_back", "wall_left", "wall_right")}

    def _add_walls(self, arena):
        """DexDiff-like scenarios: low static walls (size and position are set per episode in `_place_walls`)."""
        import xml.etree.ElementTree as ET
        if self.thin.scenario not in self.WALLS:
            raise ValueError(f"env.thin.scenario={self.thin.scenario!r}; allowed: {sorted(self.WALLS)}")
        for n in self.WALLS[self.thin.scenario]:
            body = ET.SubElement(arena.worldbody, "body", name=n, pos="0 0 -1")
            ET.SubElement(body, "geom", name=n + "_g", type="box", size="0.01 0.01 0.01", rgba="0.55 0.55 0.6 1",
                          friction="0.5 0.005 0.0001", contype="1", conaffinity="1", group="1")

    def _place_walls(self):
        c, m = self.thin, self.sim.model
        names = self.WALLS[c.scenario]
        if not names:
            return
        self.sim.forward()
        pos = self.sim.data.body_xpos[self.cube_body_id].copy()
        r, t, h = self.obj_info["radius"], c.wall_thick, c.wall_height
        hx, hy = self.table_full_size[0] / 2, self.table_full_size[1] / 2
        zc = self.table_z + h / 2
        y_in = pos[1] - r - float(self.rng.uniform(*c.wall_gap))        # inner face of the back wall
        spec = {"wall_back": ((0.0, y_in - t / 2, zc), (hx, t / 2, h / 2))}
        if c.scenario == "surround":
            w = max(c.surround_half_width, r + 0.015)
            y0, y1 = y_in - t, hy - c.surround_front_margin
            for n, sgn in (("wall_left", -1), ("wall_right", 1)):
                spec[n] = ((pos[0] + sgn * (w + t / 2), (y0 + y1) / 2, zc), (t / 2, (y1 - y0) / 2, h / 2))
        for n, (p, sz) in spec.items():
            m.body_pos[m.body_name2id(n)] = p
            m.geom_size[m.geom_name2id(n + "_g")] = sz
        self.sim.forward()
        self.wall_info = {n: dict(pos=list(map(float, p)), size=list(map(float, sz))) for n, (p, sz) in spec.items()}

    def _texture_table(self, arena):
        wood = self.thin.table_style == "wood"
        tex_path = _wood_texture(ASSET_DIR / "table_wood.png") if wood else _noise_texture(ASSET_DIR / "table_noise.png")
        tex = arena.asset.find("./texture[@name='textable']")
        for a in ("builtin", "rgb1", "rgb2", "width", "height"):
            tex.attrib.pop(a, None)
        tex.set("file", str(tex_path)); tex.set("type", "2d")
        mat = arena.asset.find("./material[@name='table_mat']")
        mat.set("texrepeat", "2 2"); mat.set("texuniform", "true"); mat.set("specular", "0.25" if wood else "0.1")
        arena.table_visual.set("material", "table_mat")

    # ------------------------------------------------------------- referanslar
    def _setup_references(self):
        super()._setup_references()
        self.hold_steps = int(round(self.thin.hold_time_s * self.control_freq))
        self.table_z = float(self.table_offset[2])
        # Varsayilan margin=1 mm; silindir-kutu temasinda nesne 1 mm havada duruyordu.
        for name in self.thin_obj.contact_geoms:
            self.sim.model.geom_margin[self.sim.model.geom_name2id(name)] = 0.0

    def _reset_internal(self):
        super()._reset_internal()
        self._air_counter = 0
        self._place_walls()
        if len(self.thin.home_q) == 7:      # alcak tabanli kurulumda varsayilan poz el masanin altinda; guvenli baslangic
            r = self.robots[0]
            self.sim.data.qpos[r._ref_joint_pos_indexes] = np.asarray(self.thin.home_q, float)
            self.sim.forward()

    # ------------------------------------------------------------ gozlemler
    def _setup_observables(self):
        obs = super()._setup_observables()
        r = self.robots[0]

        @sensor(modality="robot0_proprio")
        def gripper_width(obs_cache):
            q = np.asarray(self.sim.data.qpos[r._ref_gripper_joint_pos_indexes[r.arms[0]]])
            return np.array([q[0] - q[1]])

        @sensor(modality="robot0_proprio")
        def joint_torques(obs_cache):
            return np.array(self.sim.data.actuator_force[r._ref_arm_joint_actuator_indexes])

        for s in (gripper_width, joint_torques):
            obs[s.__name__] = Observable(name=s.__name__, sensor=s, sampling_rate=self.control_freq)
        return obs

    # ------------------------------------------------------ basari olcutu
    def object_height(self) -> float:
        """Nesne alt yuzeyinin masa ustunden yuksekligi (m)."""
        z = self.sim.data.body_xpos[self.cube_body_id][2]
        return float(z - self.obj_info["thickness"] / 2 - self.table_z)

    def _post_action(self, action):
        if self.object_height() > self.thin.lift_height:
            self._air_counter += 1
        else:
            self._air_counter = 0
        return super()._post_action(action)

    def _check_success(self) -> bool:
        return self._air_counter >= self.hold_steps

    def reward(self, action=None):
        return 1.0 if self._check_success() else 0.0

    def edge_distance(self) -> float:
        """Nesne merkezinin +y masa kenarina mesafesi (m); negatifse tasmis."""
        return float(self.table_full_size[1] / 2 - self.sim.data.body_xpos[self.cube_body_id][1])

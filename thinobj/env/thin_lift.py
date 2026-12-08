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
# Phase 10: object colours (tint multiplied with the stereo noise texture). Names are the ground truth of the language commands.
COLORS = {"red": (0.90, 0.12, 0.10), "blue": (0.15, 0.35, 0.95), "green": (0.10, 0.70, 0.20), "yellow": (0.95, 0.85, 0.10),
          "purple": (0.60, 0.20, 0.85), "orange": (1.00, 0.50, 0.05)}
COLORED_KINDS = ("pen", "coin", "card")


def target_kind(c) -> str:
    """Object kind of the scene's target from the config: book | card | coin | pen | plate."""
    if c.shape in ("pen", "plate"):
        return c.shape
    if c.shape == "disk":
        return "coin"
    return "card" if c.object_style == "plain" else "book"


def asset_dir(name: str) -> Path:
    """'Book3' -> assets/books/Book3 ; 'Magazine/Magazine2' -> assets/flatlab/Magazine/Magazine2 ;
    'gso/<Name>' -> assets/gso/<Name> (Google Scanned Objects, tools/convert_gso_objects.py)."""
    if name.startswith("gso/"):
        return ASSET_DIR / name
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


def _gray_noise_texture(path: Path, size: int = 64, seed: int = 1) -> Path:
    """Phase 10: grey version of the object noise texture in [0.55, 1] (a colour tint then reads as one clear colour; the colour noise
    texture made a yellow object look mottled green)."""
    if path.exists():
        return path
    from PIL import Image
    src = np.asarray(Image.open(_noise_texture(ASSET_DIR / "object_noise.png", size=size, seed=seed)), float).mean(-1)
    g = 0.55 + 0.45 * (src - src.min()) / (src.max() - src.min())
    Image.fromarray((np.repeat(g[..., None], 3, -1) * 255).astype(np.uint8)).save(path)
    return path


def _plate_texture(path: Path, streaks: bool, size: int = 128, seed: int = 11) -> Path:
    """Service plate glaze (data/service_plate.jpg): cream with a fine speckle (enough high frequency for stereo matching); `streaks`
    adds the blue brush strokes of the rim, running along the texture's v axis (= radially on the rim segments)."""
    if path.exists():
        return path
    from PIL import Image
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    cream = np.array([0.93, 0.90, 0.81])
    speck = gaussian_filter(rng.random((size, size)), 0.8, mode="wrap")
    speck = (speck - speck.mean()) / speck.std()
    img = cream[None, None, :] * (1 + 0.06 * speck[..., None])
    if streaks:
        blue = np.array([0.22, 0.36, 0.62])
        cols = gaussian_filter(rng.random(size), 2.0, mode="wrap")
        cols = (cols - cols.min()) / (cols.max() - cols.min())
        cols = np.clip((cols - 0.3) * 2.5, 0, 1)                          # streaks of random strength and width
        along = gaussian_filter(rng.random((size, size)), (10, 1.0), mode="wrap")
        along = np.clip((along - along.min()) / (along.max() - along.min()) * 2.0 - 0.3, 0, 1)
        a = (cols[None, :] * along)[..., None]
        img = img * (1 - 0.85 * a) + blue[None, None, :] * 0.85 * a
    img = np.clip(img, 0, 1)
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
        self.rng_d = np.random.default_rng(77)
        self.distractor_objs, self.distractor_info, self.target_color = [], [], ""
        self._tint = None
        tf = (*thin_cfg.table_size, 0.05)
        kwargs.setdefault("table_full_size", tf)
        kwargs.setdefault("table_friction", (thin_cfg.table_friction, 5e-3, 1e-4))
        super().__init__(**kwargs)

    def reseed(self, seed: int) -> None:
        self.rng = np.random.default_rng(seed)
        self.rng_d = np.random.default_rng([seed, 77])     # Phase 10 distractors / colours: a separate stream (target unchanged)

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
        if shape in ("pen", "plate"):
            return self._sample_skill_object(shape, t, k, mass, mu)
        if flat:                                        # pick the asset first: its aspect ratio sets the box half sizes
            pool = asset_pool(c.object_pool)
            asset = pool[int(rng.integers(len(pool)))]
            sx_, sy_ = load_manifest(asset)["size"][:2]
            R = float(np.hypot(*c.book_half_xy))          # same circumradius as the book (keeps the pusher start in reach)
            half = np.array([sx_, sy_]) / np.hypot(sx_, sy_) * R
        if shape == "box":
            hx, hy = (half if flat else np.asarray(c.book_half_xy if book else c.box_half_xy)) * k
            size = [hx, hy, t / 2]
            vol = 8 * hx * hy * (t / 2)
            if float(c.bend_stiffness) > 0:                         # deformable sheet: slats + bending hinges (thinobj/env/objects.py)
                from .objects import bendable_box_object
                assert not (book or flat), "bend_stiffness needs object_style=plain (mesh visuals are rigid)"
                obj = bendable_box_object("thin", hx, hy, t, mass, mu, int(c.bend_segments), float(c.bend_stiffness),
                                          solref=(0.002, 1.0), solimp=(0.95, 0.99, 0.0005))
            else:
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
            self._texture_object(obj, self._tint)
        self.obj_info = dict(shape=shape, thickness=t, mass=float(mass), friction=float(mu),
                             scale=float(k), radius=radius, asset=asset or "", bend_stiffness=float(c.bend_stiffness))
        return obj

    def _sample_skill_object(self, shape, t, k, mass, mu):
        """Phase 9.1 objects (thinobj/env/objects.py). obj_info adds `h_e` (reachable edge height above the support, formulation §1),
        `length` (longest extent) and `pose` (lying | upright)."""
        from .objects import pen_object, plate_object
        c = self.thin
        phys = dict(solref=(0.002, 1.0), solimp=(0.95, 0.99, 0.0005))
        if shape == "pen":
            r, hl = t / 2, c.pen_half_len * k
            upright = c.scenario == "holder"
            obj = pen_object("thin", r, hl, mass, mu, upright=upright, **phys)
            h_e = (2 * hl - c.holder_height) if upright else t     # upright: the length sticking out of the holder (before tilting)
            # radius = horizontal circumradius used for placement; upright: the holder's outer radius (the holder is built around the pen)
            rad = c.holder_inner_radius + c.holder_wall if upright else hl
            info = dict(length=2 * hl, pose="upright" if upright else "lying", radius=float(rad), pen_radius=float(r))
        else:
            from .objects import plate_geometry
            R = c.plate_radius * k
            rim_h = float(self.rng.uniform(*c.plate_rim_height))
            mass = float(self.rng.uniform(*c.plate_mass_range))       # a plate is much heavier than the 5-30 g thin objects
            obj = plate_object("thin", R, rim_h, c.plate_rim_thick, mass, mu, **phys)
            geo = plate_geometry(R, rim_h, c.plate_rim_thick)
            h_e = rim_h
            info = dict(length=2 * R, pose="lying", radius=float(R), rim_height=rim_h, rim_t=float(c.plate_rim_thick),
                        lip_gap=geo["lip_gap"], rim_slope_deg=float(np.degrees(geo["alpha"])))
        if shape == "plate":
            self._texture_plate(obj)
        elif c.object_texture:
            self._texture_object(obj, self._tint)
        self.obj_info = dict(shape=shape, thickness=t, mass=float(mass), friction=float(mu), scale=float(k), asset="",
                             h_e=float(h_e), **info)
        return obj

    @staticmethod
    def _texture_plate(obj):
        """Cream glaze on the foot / well, cream with blue streaks on the rim (visual geoms only)."""
        import xml.etree.ElementTree as ET
        for name, streaks in (("glaze", False), ("rim", True)):
            tex = _plate_texture(ASSET_DIR / f"plate_{name}.png", streaks)
            ET.SubElement(obj.asset, "texture", name=f"plate_{name}_tex", type="2d", file=str(tex))
            ET.SubElement(obj.asset, "material", name=f"plate_{name}_mat", texture=f"plate_{name}_tex", texrepeat="1 1",
                          specular="0.3", shininess="0.4")
        for g in obj.get_obj().iter("geom"):
            if g.get("group") == "1":
                g.set("material", "plate_rim_mat" if "rim" in (g.get("name") or "") else "plate_glaze_mat")
                g.set("rgba", "1 1 1 1")

    @staticmethod
    def _texture_object(obj, tint=None, prefix=""):
        """Nesnenin gorsel geom'una dokulu materyal ver (stereo eslestirme dokusuz yuzde calismaz).
        Yalniz gorunum: carpisma geom'u, kutle ve surtunme degismez; rgba dokuyla carpilir.
        Phase 10: `tint` colours the object (multiplied with the texture); `prefix` keeps asset names unique with several objects."""
        import xml.etree.ElementTree as ET
        tex_path = (_noise_texture(ASSET_DIR / "object_noise.png", size=64, seed=1) if tint is None else
                    _gray_noise_texture(ASSET_DIR / "object_noise_gray.png"))
        ET.SubElement(obj.asset, "texture", name=prefix + "tex", type="2d", file=str(tex_path))
        ET.SubElement(obj.asset, "material", name=prefix + "mat", texture=prefix + "tex", texrepeat="1 1", specular="0.1")
        rgba = " ".join(f"{v:.3f}" for v in (*tint, 1.0)) if tint is not None else "1 1 1 1"
        for g in obj.get_obj().iter("geom"):
            if g.get("group") == "1":
                g.set("material", prefix + "mat")
                g.set("rgba", rgba)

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
        if c.stereo_top:
            tp = np.asarray(c.stereo_top_pos, float) + [0, 0, dz]
            q2, right2 = look_at_quat(tp, np.asarray(c.stereo_top_target, float) + [0, 0, dz])
            for name, sgn in (("stereo_top_left", -1), ("stereo_top_right", 1)):
                arena.set_camera(name, tp + sgn * half * right2, q2, camera_attribs={"fovy": str(c.stereo_fovy)})

        if c.distractors > 0:
            for name, sgn in (("stereo_wide_left", -1), ("stereo_wide_right", 1)):
                qw, rw = look_at_quat(np.asarray(c.wide_pos, float) + [0, 0, dz], np.asarray(c.wide_target, float) + [0, 0, dz])
                arena.set_camera(name, np.asarray(c.wide_pos, float) + [0, 0, dz] + sgn * half * rw, qw,
                                 camera_attribs={"fovy": str(c.wide_fovy)})
            tk = target_kind(c)
            self.target_color = str(self.rng_d.choice(sorted(COLORS))) if tk in COLORED_KINDS else ""
            self._tint = COLORS.get(self.target_color)
        else:
            self.target_color, self._tint = "", None
        self.cube = self.thin_obj = self._sample_object()  # `cube` adi Lift ile uyum icin
        if self.thin_obj is not None:
            self.obj_info["kind"], self.obj_info["color"] = target_kind(c), self.target_color
        self.distractor_objs, self.distractor_info = self._sample_distractors() if c.distractors > 0 else ([], [])
        hy = self.table_full_size[1] / 2
        d0, d1 = c.edge_dist_range
        if self.obj_info["shape"] == "box" and c.object_style in ("book", "flatlab"):
            # the whole object must start on the table (centre-to-edge distance >= circumradius + margin). The pusher start
            # point (centre y - back extent - 2 cm) must stay inside the arm's reach (y >= ~0.15 m; seeds with 0.13 failed),
            # so d + radius <= edge_y - 0.02 - 0.15.
            r = self.obj_info["radius"]
            d0 = max(d0, r + 0.005)
            d1 = max(d0, min(d0 + 0.02, hy - 0.17 - r))
        if self.obj_info["shape"] == "pen":                     # whole object (or the holder) on the table
            r = self.obj_info["radius"]
            d0 = max(d0, r + 0.005)
            d1 = max(d1, d0)
        if self.obj_info["shape"] == "plate":                   # near lip plate_edge_gap from the free edge (the rim lift needs it there)
            r = self.obj_info["radius"]
            d0, d1 = r + c.plate_edge_gap[0], r + c.plate_edge_gap[1]
        if c.scenario == "drawer":                              # room for the front wall between the object and the edge
            r = self.obj_info["radius"]
            d0 = max(d0, r + (c.drawer_gap_front or c.drawer_gap)[1] + c.wall_thick + 0.01)
            d1 = max(d1, d0)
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
                                      mujoco_objects=[self.thin_obj, *self.distractor_objs] if self.distractor_objs else self.thin_obj)
        if c.cloth:
            from .cloth import add_cloth
            add_cloth(self.model, c, self.table_offset[2])

    # ------------------------------------------------------- Phase 10 distractors
    def _sample_distractors(self):
        """Distractor kinds: a same-kind twin in another colour when the target is a pen / coin / card (the noun alone is then
        ambiguous), the rest distinct kinds other than the target's (at most one book and one plate: their visual assets are shared)."""
        c, rng = self.thin, self.rng_d
        tk = target_kind(c)
        kinds = [tk] if tk in COLORED_KINDS else []
        others = [k for k in c.distractor_kinds if k != tk]
        rng.shuffle(others)
        kinds = (kinds + others)[:c.distractors]
        objs, infos = [], []
        for i, kind in enumerate(kinds):
            if kind in COLORED_KINDS:
                pool = sorted(set(COLORS) - ({self.target_color} if kind == tk else set()))
                color = str(rng.choice(pool))
            else:
                color = ""
            o, info = self._make_distractor(kind, f"distr{i}", color)
            objs.append(o)
            infos.append(dict(kind=kind, color=color, name=f"distr{i}", **info))
        return objs, infos

    def _make_distractor(self, kind, name, color):
        from .objects import pen_object, plate_object
        c, rng = self.thin, self.rng_d
        k = float(rng.uniform(*c.size_scale_range))
        mu, mass = float(rng.uniform(*c.friction_range)), float(rng.uniform(*c.mass_range))
        phys = dict(solref=(0.002, 1.0), solimp=(0.95, 0.99, 0.0005))
        tint = COLORS.get(color)
        if kind == "pen":
            t = float(rng.uniform(0.006, 0.010))
            hl = c.pen_half_len * k
            obj = pen_object(name, t / 2, hl, mass, mu, **phys)
            self._texture_object(obj, tint, name + "_")
            return obj, dict(radius=float(hl), z=t / 2, thickness=t, length=2 * hl, shape="pen")
        if kind == "coin":
            t, r = float(rng.choice([0.002, 0.003])), 0.0125 * k
            obj = CylinderObject(name=name, size=[r, t / 2], density=mass / (np.pi * r * r * t), friction=(mu, 5e-3, 1e-4),
                                 rgba=[1, 1, 1, 1], rng=rng, **phys)
            self._texture_object(obj, tint, name + "_")
            return obj, dict(radius=float(r), z=t / 2, thickness=t, length=2 * r, shape="disk")
        if kind in ("card", "book"):
            t = 0.003 if kind == "card" else float(rng.uniform(0.003, 0.005))
            hx, hy = np.asarray([0.015, 0.010] if kind == "card" else c.book_half_xy) * k
            obj = BoxObject(name=name, size=[hx, hy, t / 2], density=mass / (8 * hx * hy * t / 2), friction=(mu, 5e-3, 1e-4),
                            rgba=[1, 1, 1, 1], rng=rng, **phys)
            if kind == "book":
                self._mesh_visual(obj, hx, hy, t, f"Book{int(rng.integers(1, 6))}")
            else:
                self._texture_object(obj, tint, name + "_")
            return obj, dict(radius=float(np.hypot(hx, hy)), z=t / 2, thickness=t, length=2 * float(max(hx, hy)), shape="box")
        if kind == "plate":
            R = c.plate_radius * k
            rim_h = float(rng.uniform(*c.plate_rim_height))
            obj = plate_object(name, R, rim_h, c.plate_rim_thick, float(rng.uniform(*c.plate_mass_range)), mu, **phys)
            self._texture_plate(obj)
            return obj, dict(radius=float(R), z=rim_h / 2, thickness=0.003, length=2 * R, shape="plate")
        raise ValueError(kind)

    def _place_distractors(self):
        """Beside the target: outside its x corridor (|dx| >= r_target + r + gap), not overlapping each other, whole footprint on the
        table, random yaw. A distractor that does not fit is parked on the floor beside the table (`placed` False)."""
        if not self.distractor_objs:
            return
        c, rng, m = self.thin, self.rng_d, self.sim.model
        hx, hy = self.table_full_size[0] / 2, self.table_full_size[1] / 2
        self.sim.forward()
        tp = self.sim.data.body_xpos[self.cube_body_id]
        rt = self.obj_info["radius"]
        placed = []
        for i, (obj, info) in enumerate(zip(self.distractor_objs, self.distractor_info)):
            r = info["radius"]
            pos = None
            for _ in range(500):
                x, y = rng.uniform(-hx + r + 0.02, hx - r - 0.02), rng.uniform(-hy + r + 0.02, hy - r - 0.02)
                if abs(x - tp[0]) < rt + r + c.distractor_gap:
                    continue
                if any(np.hypot(x - px, y - py) < r + pr + 0.015 for px, py, pr in placed):
                    continue
                pos = (x, y)
                break
            yaw = float(rng.uniform(-np.pi, np.pi))
            q = [np.cos(yaw / 2), 0.0, 0.0, np.sin(yaw / 2)]
            if pos is None:
                xyz, info["placed"] = [hx + 0.5 + 0.3 * i, 0.0, info["z"] + 0.001], False
            else:
                placed.append((*pos, r))
                xyz, info["placed"] = [pos[0], pos[1], self.table_z + info["z"] + 0.0005], True
            self.sim.data.set_joint_qpos(obj.joints[0], np.concatenate([xyz, q]))
            info["pos"], info["yaw"] = [float(v) for v in xyz], yaw
            info["body_id"] = int(m.body_name2id(obj.root_body))
        self.sim.forward()

    HOLDER_SEG = 16
    WALLS = {"empty": (), "basic": ("wall_back",), "broad": (), "surround": ("wall_back", "wall_left", "wall_right"),
             # Phase 9.1: pen holder (ring of boxes around an upright pen), drawer (4 walls around a flat object, no free edge)
             "holder": tuple(f"holder_{i}" for i in range(HOLDER_SEG)),
             "drawer": ("wall_back", "wall_front", "wall_left", "wall_right")}

    def _add_walls(self, arena):
        """DexDiff-like scenarios: low static walls (size and position are set per episode in `_place_walls`)."""
        import xml.etree.ElementTree as ET
        if self.thin.scenario not in self.WALLS:
            raise ValueError(f"env.thin.scenario={self.thin.scenario!r}; allowed: {sorted(self.WALLS)}")
        if self.thin.scenario == "holder" and self.thin.shape != "pen":
            raise ValueError("env.thin.scenario=holder needs env.thin.shape=pen")
        # Phase 9.2: the holder / drawer fixtures get a noise texture (stereo matching fails on uniform faces). The Phase 8 walls stay
        # plain so the Phase 8 stereo results remain reproducible.
        textured = self.thin.scenario in ("holder", "drawer")
        if textured:
            tex = _noise_texture(ASSET_DIR / "fixture_noise.png", size=256, seed=7)
            ET.SubElement(arena.asset, "texture", name="fixture_tex", type="2d", file=str(tex))
            ET.SubElement(arena.asset, "material", name="fixture_mat", texture="fixture_tex", texrepeat="3 3", texuniform="true",
                          specular="0.1")
        for n in self.WALLS[self.thin.scenario]:
            body = ET.SubElement(arena.worldbody, "body", name=n, pos="0 0 -1")
            extra = dict(material="fixture_mat", rgba="1 1 1 1") if textured else dict(rgba="0.55 0.55 0.6 1")
            ET.SubElement(body, "geom", name=n + "_g", type="box", size="0.01 0.01 0.01",
                          friction="0.5 0.005 0.0001", contype="1", conaffinity="1", group="1", **extra)

    def _place_walls(self):
        c, m = self.thin, self.sim.model
        names = self.WALLS[c.scenario]
        if not names:
            return
        self.sim.forward()
        pos = self.sim.data.body_xpos[self.cube_body_id].copy()
        r, t, h = self.obj_info["radius"], c.wall_thick, c.wall_height
        hx, hy = self.table_full_size[0] / 2, self.table_full_size[1] / 2
        if c.scenario == "holder":
            spec = self._holder_spec(pos)
        elif c.scenario == "drawer":
            spec = self._drawer_spec(pos)
        else:
            spec = self._wall_spec(pos, r, t, h, hx, hy)
        for n, (p, sz, *q) in spec.items():
            m.body_pos[m.body_name2id(n)] = p
            if q:
                m.body_quat[m.body_name2id(n)] = q[0]
            m.geom_size[m.geom_name2id(n + "_g")] = sz
        self.sim.forward()
        self.wall_info = {n: dict(pos=list(map(float, v[0])), size=list(map(float, v[1]))) for n, v in spec.items()}

    def _holder_spec(self, pos):
        """Ring of HOLDER_SEG boxes centred on the pen's sampled (x, y); the pen itself is set upright/tilted in `_pose_pen_in_holder`."""
        c = self.thin
        ri, w, H = c.holder_inner_radius, c.holder_wall, c.holder_height
        seg = 2 * (ri + w) * np.tan(np.pi / self.HOLDER_SEG) + 1e-3
        spec = {}
        for i in range(self.HOLDER_SEG):
            a = 2 * np.pi * i / self.HOLDER_SEG
            rr = ri + w / 2
            spec[f"holder_{i}"] = ((pos[0] + rr * np.cos(a), pos[1] + rr * np.sin(a), self.table_z + H / 2), (w / 2, seg / 2, H / 2),
                                   np.array([np.cos(a / 2), 0.0, 0.0, np.sin(a / 2)]))
        self.holder_center = np.array([pos[0], pos[1]])
        return spec

    def _drawer_spec(self, pos):
        """4 walls around the object, each inner face `drawer_gap` (sampled per wall) beyond the object's circumradius."""
        c = self.thin
        r, t, H = self.obj_info["radius"], c.wall_thick, c.drawer_wall_height
        g = self.rng.uniform(*c.drawer_gap, size=4)                 # back, front, left, right
        if c.drawer_gap_x:
            g[2:] = self.rng.uniform(*c.drawer_gap_x, size=2)
        if c.drawer_gap_front:
            g[1] = self.rng.uniform(*c.drawer_gap_front)
        y0, y1 = pos[1] - r - g[0], pos[1] + r + g[1]               # inner faces
        x0, x1 = pos[0] - r - g[2], pos[0] + r + g[3]
        zc, hz = self.table_z + H / 2, H / 2
        lx, ly = (x1 - x0) / 2 + t, (y1 - y0) / 2 + t
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        self.drawer_inner = dict(x=(float(x0), float(x1)), y=(float(y0), float(y1)), height=float(H))
        return {"wall_back": ((cx, y0 - t / 2, zc), (lx, t / 2, hz)), "wall_front": ((cx, y1 + t / 2, zc), (lx, t / 2, hz)),
                "wall_left": ((x0 - t / 2, cy, zc), (t / 2, ly, hz)), "wall_right": ((x1 + t / 2, cy, zc), (t / 2, ly, hz))}

    def _wall_spec(self, pos, r, t, h, hx, hy):
        c = self.thin
        zc = self.table_z + h / 2
        y_in = pos[1] - r - float(self.rng.uniform(*c.wall_gap))        # inner face of the back wall
        spec = {"wall_back": ((0.0, y_in - t / 2, zc), (hx, t / 2, h / 2))}
        if c.scenario == "surround":
            w = max(c.surround_half_width, r + 0.015)
            y0, y1 = y_in - t, hy - c.surround_front_margin
            for n, sgn in (("wall_left", -1), ("wall_right", 1)):
                spec[n] = ((pos[0] + sgn * (w + t / 2), (y0 + y1) / 2, zc), (t / 2, (y1 - y0) / 2, h / 2))
        return spec

    def _pose_pen_in_holder(self):
        """Pen inside the holder at its resting lean: bottom against the inner wall on one side, the shaft resting on the rim on the opposite
        side, so tan(theta) = (2 (r_i - r) - margin) / H (~21 deg for the defaults; a pen started more upright falls to this lean, measured
        20.4-21.3 deg). The lean azimuth is random."""
        c = self.thin
        r, L = self.obj_info["pen_radius"], self.obj_info["length"]
        ri, H = c.holder_inner_radius, c.holder_height
        th = float(np.arctan((2 * (ri - r) - 0.0005) / H))
        az = float(self.rng.uniform(-np.pi, np.pi))
        u = np.array([np.cos(az), np.sin(az)])                          # lean direction
        base = self.holder_center - u * (ri - r - 0.001)
        axis = np.array([np.sin(th) * u[0], np.sin(th) * u[1], np.cos(th)])  # pen axis (bottom -> top)
        centre = np.array([*base, self.table_z]) + axis * L / 2 + np.array([0, 0, r * np.sin(th) + 0.0005])
        rot_axis = np.cross([0, 0, 1.0], axis)
        n = np.linalg.norm(rot_axis)
        q = np.array([1.0, 0, 0, 0]) if n < 1e-9 else np.array([np.cos(th / 2), *(np.sin(th / 2) * rot_axis / n)])
        self.sim.data.set_joint_qpos(self.thin_obj.joints[0], np.concatenate([centre, q]))
        self.sim.forward()
        self.obj_info["tilt_deg"] = float(np.rad2deg(th))
        self.obj_info["h_e"] = float(axis[2] * L - c.holder_height)   # length sticking out above the rim (vertical)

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
        if self.thin.gripper_kp > 0:          # Phase 9: stiffer finger position servo (config comment: ThinCfg.gripper_kp)
            m = self.sim.model
            for i in range(m.nu):
                if "gripper" in (m.actuator_id2name(i) or ""):
                    m.actuator_gainprm[i, 0] = self.thin.gripper_kp
                    m.actuator_biasprm[i, 1] = -self.thin.gripper_kp
        # Varsayilan margin=1 mm; silindir-kutu temasinda nesne 1 mm havada duruyordu.
        for o in [self.thin_obj, *self.distractor_objs]:
            for name in o.contact_geoms:
                self.sim.model.geom_margin[self.sim.model.geom_name2id(name)] = 0.0

    def _reset_internal(self):
        super()._reset_internal()
        self._air_counter = 0
        self._place_distractors()
        self._place_walls()
        if self.thin.scenario == "holder":
            self._pose_pen_in_holder()
        if self.thin.cloth:                  # park the rigid object off the reachable area, random cloth pose
            from .cloth import place
            jn = self.thin_obj.joints[0]
            q = self.sim.data.get_joint_qpos(jn).copy()
            q[:3] = [0.33, -0.25, self.table_offset[2] + 0.02]
            self.sim.data.set_joint_qpos(jn, q)
            self.cloth_pose = place(self, self.rng, self.thin)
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
        """Nesne alt yuzeyinin masa ustunden yuksekligi (m). Phase 9.1: pen / plate use the lowest point of the collision geoms, and in
        the pen holder the reference is the holder rim (the pen counts as lifted once its bottom is lift_height above the rim)."""
        if self.obj_info["shape"] in ("pen", "plate"):
            from .objects import body_bottom_z
            ref = self.table_z + (self.thin.holder_height if self.thin.scenario == "holder" else 0.0)
            return float(body_bottom_z(self.sim, self.cube_body_id) - ref)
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

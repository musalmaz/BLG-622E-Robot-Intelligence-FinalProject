#!/usr/bin/env python
"""Report figures from the simulation (docs/figures/). Renders with mujoco.Renderer (EGL), runs one episode per skill and keeps a frame at
each phase change. PYTHONPATH=. python tools/make_report_figures.py [--only setup scenes skills stereo kitchen]"""
import argparse
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from thinobj.config import load_config
from thinobj.env.scenarios import scene_override
from thinobj.experiments.runner import make_env
from thinobj.skills import make_skills
from thinobj.skills.runner import prepare_skill_episode

OUT = "docs/figures"
W, H = 640, 480
p = argparse.ArgumentParser()
p.add_argument("--only", nargs="*", default=["setup", "scenes", "skills", "stereo", "kitchen"])
a = p.parse_args()
os.makedirs(OUT, exist_ok=True)
try:
    FONT = ImageFont.truetype("DejaVuSans-Bold.ttf", 22)
except OSError:
    FONT = ImageFont.load_default()


def env_for(scene, th, extra=()):
    cfg = load_config("configs/final.yaml", [*scene_override(scene), f"env.thin.thickness_mm={th}", *extra])
    return cfg, make_env(cfg)


def render(env, lookat, dist, az, el, w=W, h=H, cam=None):
    m = env.sim.model._model
    m.vis.global_.offwidth, m.vis.global_.offheight = max(m.vis.global_.offwidth, w), max(m.vis.global_.offheight, h)
    r = mujoco.Renderer(m, h, w)
    if cam is None:
        cam = mujoco.MjvCamera()
        cam.lookat[:] = lookat
        cam.distance, cam.azimuth, cam.elevation = dist, az, el
    r.update_scene(env.sim.data._data, camera=cam)
    img = r.render().copy()
    r.close()
    return img


def label(img, text):
    im = Image.fromarray(img)
    d = ImageDraw.Draw(im)
    x0, y0, x1, y1 = d.textbbox((10, 8), text, font=FONT)
    d.rectangle([x0 - 6, y0 - 4, x1 + 6, y1 + 4], fill=(0, 0, 0))
    d.text((10, 8), text, fill=(255, 255, 255), font=FONT)
    return np.array(im)


def grid(imgs, cols, path, scale=1.0):
    h, w = imgs[0].shape[:2]
    rows = (len(imgs) + cols - 1) // cols
    canvas = np.full((rows * h + (rows - 1) * 6, cols * w + (cols - 1) * 6, 3), 255, np.uint8)
    for i, im in enumerate(imgs):
        r, c = divmod(i, cols)
        canvas[r * (h + 6):r * (h + 6) + h, c * (w + 6):c * (w + 6) + w] = im
    out = Image.fromarray(canvas)
    if scale != 1.0:
        out = out.resize((int(out.width * scale), int(out.height * scale)), Image.LANCZOS)
    out.save(path)
    print("saved", path, out.size, flush=True)


def obj_pos(env):
    return env.sim.data.body_xpos[env.cube_body_id].copy()


if "setup" in a.only:
    cfg, env = env_for("flat_table", 3, ["env.thin.stereo_top=true"])
    env.reseed(3); env.reset()
    p0 = obj_pos(env)
    a1 = render(env, [0.0, 0.2, env.table_z - 0.1], 1.9, 150, -22, 960, 720)
    a2 = render(env, [p0[0], p0[1], env.table_z], 0.55, 200, -35, 960, 720)
    grid([label(a1, "robot, table and free edge (+y)"), label(a2, "thin book near the edge")], 2, f"{OUT}/setup.png", 0.6)
    env.close()

if "scenes" in a.only:
    tiles = []
    for sc, th, seed, txt in [("flat_table", 3, 1, "flat_table: 3 mm book (C)"), ("pen_table", 8, 1, "pen_table: pen (A)"),
                              ("coin_table", 2, 1, "coin_table: 2 mm coin (A)"), ("plate_table", 3, 1, "plate_table: plate (A2)"),
                              ("pen_holder", 8, 1, "pen_holder: pen in a holder (B)"), ("card_drawer", 3, 1, "card_drawer: drawer (none)")]:
        cfg, env = env_for(sc, th)
        env.reseed(seed); env.reset()
        p0 = obj_pos(env)
        d = 0.75 if sc in ("plate_table",) else 0.45 if sc != "pen_holder" else 0.55
        tiles.append(label(render(env, [p0[0], p0[1], env.table_z + 0.03], d, 210, -40), txt))
        env.close()
    grid(tiles, 3, f"{OUT}/scenes.png", 0.6)

if "skills" in a.only:
    skills = make_skills()
    # scene, thickness, skill, seed, camera (distance, azimuth, elevation), phases to keep (None = every change)
    jobs = [("flat_table", 3, "edge_slide", 2, (0.55, 150, -18)), ("pen_table", 8, "direct_pinch", 2, (0.5, 150, -25)),
            ("plate_table", 3, "rim_lift", 2, (0.75, 150, -22)), ("pen_holder", 8, "axial_extract", 2, (0.85, 150, -12))]
    for sc, th, sk, seed, (dist, az, el) in jobs:
        cfg, env = env_for(sc, th, ["ablation.perception=oracle", "ablation.monitor=rule", "ablation.recovery_on=true"])
        ctx, fsm, row = prepare_skill_episode(env, cfg, skills, seed, sk)
        frames, last, look = [], None, None
        p0 = obj_pos(env)
        look = [p0[0], p0[1] + (0.05 if sk == "edge_slide" else 0.0), env.table_z + (0.12 if sk == "axial_extract" else 0.03)]
        frames.append(label(render(env, look, dist, az, el), "start"))
        steps = 0
        while steps < 2400:
            ph = fsm.states[fsm.idx][0] if 0 <= fsm.idx < len(fsm.states) else "done"
            if ph != last and last is not None:                   # the frame at the END of each phase
                frames.append(label(render(env, look, dist, az, el), f"after {last}"))
            last = ph
            act = fsm.step()
            if act is None:
                break
            obs, *_ = env.step(act)
            ctx.obs = obs
            steps += 1
        frames.append(label(render(env, look, dist, az, el), f"end: {'lifted' if env._check_success() else fsm.result}"))
        print(sc, sk, "success", env._check_success(), "phases", len(frames), flush=True)
        if len(frames) > 6:                                   # keep start, end and evenly spaced phase ends
            idx = np.linspace(0, len(frames) - 1, 6).round().astype(int)
            frames = [frames[i] for i in sorted(set(idx))]
        grid(frames, 3, f"{OUT}/skill_{sk}.png", 0.5)
        env.close()

if "stereo" in a.only:
    from thinobj.perception.depth import camera_pose
    from thinobj.perception.stereo import StereoCfg, sgbm_depth
    cfg, env = env_for("flat_table", 3)
    env.reseed(4); env.reset()
    m = env.sim.model._model
    r = mujoco.Renderer(m, 480, 640)
    imgs = {}
    for n in ("stereo_left", "stereo_right"):
        r.update_scene(env.sim.data._data, camera=n)
        imgs[n] = r.render().copy()
    r.close()
    _, _, fovy = camera_pose(env, "stereo_left")
    f = 0.5 * 480 / np.tan(np.deg2rad(fovy) / 2)
    depth, ok, _ = sgbm_depth(imgs["stereo_left"], imgs["stereo_right"], f, float(env.thin.stereo_baseline),
                              StereoCfg(block=cfg.perception.stereo_block, mode=cfg.perception.stereo_mode))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.cm as cm
    from thinobj.perception.depth import backproject
    pc, Rc, _ = camera_pose(env, "stereo_left")
    P, _ = backproject(np.where(ok, depth, 0.0), Rc, pc, fovy, 480, 640)
    hgt = (P[..., 2] - env.table_z) * 1e3                   # height above the table (mm); the table plane is flat at table_z
    valid = ok & (hgt > -5) & (hgt < 40)
    col = (cm.viridis(np.clip(hgt / 10.0, 0, 1))[..., :3] * 255).astype(np.uint8)
    col[~valid] = 0
    grid([label(imgs["stereo_left"], "left camera"), label(imgs["stereo_right"], "right camera"), label(col, "SGBM: height above table, 0-10 mm")], 3,
         f"{OUT}/stereo.png", 0.6)
    env.close()

if "kitchen" in a.only:
    from thinobj.language.scene_objects import perceive_objects
    from thinobj.skills.base import depth_cfg
    tiles = []
    for kind, th, seed in (("pen", 8, 1300003), ("coin", 2, 1300041 - 40)):
        cfg, env = env_for(f"kitchen_{kind}", th, ["ablation.perception=stereo", "perception.stereo_method=sgbm"])
        env.reseed(seed); env.reset()
        path = f"{OUT}/_kitchen_{kind}.png"
        perceive_objects(env, depth_cfg(cfg), seed, image_path=path)
        tiles.append(np.array(Image.open(path).convert("RGB")))
        os.remove(path)
        env.close()
    grid(tiles, 2, f"{OUT}/kitchen.png", 0.5)

"""Phase 10: perceive every object on the table (target and distractors) for the grounders.

Like the 9.2 scene perception: the simulator segmentation says which pixels belong to which object, all geometry comes from stereo
matching (SGBM) on the wide overhead pair `stereo_wide_left/right`, and the colour from the mean pixel colour of the left image.
Output per object: a display id (1..N, shuffled per scene), measured class (rod | small_disk | small_rect | large_rect | dish), size,
colour name, and the ground truth (body id, kind, colour) kept apart for scoring only."""
from __future__ import annotations

import colorsys
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

import numpy as np

from ..perception.depth import PerceptionError
from ..perception.scene import measure, object_features

WIDE = "stereo_wide_left"
# hue (deg) of each colour name, from the rendered tints (thinobj/env/thin_lift.py COLORS) under the scene light
HUES = {"red": 2, "orange": 25, "yellow": 52, "green": 128, "blue": 225, "purple": 280}
CLASS_TEXT = {"rod": "long thin rod", "small_disk": "small flat disk", "small_rect": "small flat rectangle",
              "large_rect": "large flat rectangle", "dish": "round dish with a raised rim", "unknown": "unknown object"}


def scene_bodies(env) -> list:
    """Ground truth: [dict(body_id, kind, color, target)] for the target and every distractor placed on the table."""
    out = [dict(body_id=int(env.cube_body_id), kind=env.obj_info.get("kind", ""), color=env.obj_info.get("color", ""), target=True)]
    for d in env.distractor_info:
        if d.get("placed"):
            out.append(dict(body_id=int(d["body_id"]), kind=d["kind"], color=d["color"], target=False))
    return out


@contextmanager
def focus(env, body_id: int):
    """Point the perception (which measures `env.cube_body_id`) at another object; restored on exit."""
    old = env.cube_body_id
    env.cube_body_id = body_id
    try:
        yield
    finally:
        env.cube_body_id = old


def measured_class(o: dict) -> str:
    """scene.object_features output -> coarse class. A box longer than 50 mm is a large rectangle (books 70-100 mm, cards 26-35 mm)."""
    if o["shape"] == "pen":
        return "rod"
    if o["shape"] == "plate":
        return "dish"
    if o["shape"] == "disk":
        return "small_disk" if o["L"] < 0.05 else "large_rect"
    return "large_rect" if o["L"] > 0.05 else "small_rect"


def color_name(rgb) -> str:
    r, g, b = (float(v) / 255 for v in rgb)
    h, s, v = colorsys.rgb_to_hsv(r, g, b)
    if s < 0.25:
        return "white" if v > 0.6 else "grey"
    hue = h * 360
    return min(HUES, key=lambda n: min(abs(hue - HUES[n]), 360 - abs(hue - HUES[n])))


def _render(env, cam, W, H, seg=False):
    import mujoco
    m = env.sim.model._model
    m.vis.global_.offwidth, m.vis.global_.offheight = max(m.vis.global_.offwidth, W), max(m.vis.global_.offheight, H)
    r = mujoco.Renderer(m, H, W)
    r.update_scene(env.sim.data._data, camera=cam)
    if seg:
        r.enable_segmentation_rendering()
    img = r.render().copy()
    r.close()
    return img


def _body_mask(env, seg, body_id):
    ids = np.nonzero(env.sim.model.geom_bodyid == body_id)[0]
    return (seg[..., 1] == 5) & np.isin(seg[..., 0], ids)


def perceive_objects(env, depth_c, seed: int, image_path=None, W=1024, H=768) -> list:
    """Measure every object; optionally save the marked overview image (numbered labels next to each object). Returns the object list
    sorted by display id."""
    from scipy import ndimage
    bodies = scene_bodies(env)
    order = np.random.default_rng([seed, 5]).permutation(len(bodies))
    rgb = _render(env, WIDE, W, H)
    seg = _render(env, WIDE, W, H, seg=True)
    c = replace(depth_c, camera=WIDE)
    objs = []
    for disp, i in enumerate(order, 1):
        b = bodies[int(i)]
        rec = dict(id=disp, truth=b)
        with focus(env, b["body_id"]):
            try:
                o = None
                for k in range(3):
                    try:
                        M = measure(env, c, np.random.default_rng([seed, 6, disp, k]))
                        o = object_features(env, M)
                        break
                    except PerceptionError:
                        if k == 2:
                            raise
                rec.update(cls=measured_class(o), L_mm=round(o["L"] * 1e3, 1), W_mm=round(o["W"] * 1e3, 1),
                           t_mm=round(o["t"] * 1e3, 1), h_mm=round(o["h_e"] * 1e3, 1), pos=[round(v, 4) for v in o["pos"]])
            except PerceptionError as ex:
                rec.update(cls="unknown", error=str(ex)[:120])
        mask = _body_mask(env, seg, b["body_id"])
        core = ndimage.binary_erosion(mask, iterations=2)
        core = core if core.sum() >= 10 else mask
        if mask.sum():
            rec["color"] = color_name(np.median(rgb[core], 0))
            ys, xs = np.nonzero(mask)
            rec["px"] = [float(xs.mean()), float(ys.mean())]
            rec["px_r"] = float(max(xs.max() - xs.min(), ys.max() - ys.min()) / 2)
        else:
            rec["color"] = "unknown"
        objs.append(rec)
    if image_path is not None:
        save_marked(rgb, objs, image_path)
    return objs


def save_marked(rgb, objs, path):
    """Set-of-marks image: a white numbered tag beside each object (not on it, so the colour stays visible)."""
    from PIL import Image, ImageDraw, ImageFont
    img = Image.fromarray(np.ascontiguousarray(rgb))
    d = ImageDraw.Draw(img)
    try:
        font = ImageFont.truetype("DejaVuSans-Bold.ttf", 26)
    except OSError:
        font = ImageFont.load_default()
    for o in objs:
        if "px" not in o:
            continue
        x, y = o["px"]
        off = o["px_r"] + 16
        tx, ty = x + off * 0.7, y - off * 0.7
        tx, ty = min(max(tx, 18), img.width - 18), min(max(ty, 18), img.height - 18)
        d.line([(x, y), (tx, ty)], fill=(255, 255, 255), width=2)
        d.ellipse([tx - 17, ty - 17, tx + 17, ty + 17], fill=(255, 255, 255), outline=(0, 0, 0), width=2)
        d.text((tx, ty), str(o["id"]), fill=(0, 0, 0), font=font, anchor="mm")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    img.save(path)
    return path


def describe(objs) -> str:
    """Text list of the measured objects (the same information every grounder gets)."""
    lines = []
    for o in objs:
        if o["cls"] == "unknown":
            lines.append(f"{o['id']}: unknown object, colour {o['color']}")
        else:
            lines.append(f"{o['id']}: {CLASS_TEXT[o['cls']]}, {o['L_mm']:.0f} x {o['W_mm']:.0f} mm, {o['h_mm']:.0f} mm high, "
                         f"colour {o['color']}")
    return "\n".join(lines)

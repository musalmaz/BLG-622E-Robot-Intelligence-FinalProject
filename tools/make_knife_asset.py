#!/usr/bin/env python
"""Procedurally build a flat kitchen-knife asset (inspired by data/knife.png: a chef's knife lying on a counter edge).

Writes thinobj/env/assets/flatlab/Knife/<Name>/ in the same format as tools/convert_flatlab_objects.py:
  manifest.json  {"size": [x, y, z], "parts": [...]}   x = short side (blade width), y = long side, z = thickness
  partN.obj/png  extruded convex polygons (blade, bolster, handle, rivets), metres, centred in xy, z in [0, size_z]
The mesh is only a visual: ThinLift scales it to the (2hx, 2hy, t) collision box (object_style=flatlab).
  python tools/make_knife_asset.py
"""
import json
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "thinobj" / "env" / "assets" / "flatlab" / "Knife"

# name -> (blade length, blade width, handle length, handle width, tip x-offset as fraction of width)
VARIANTS = {"Knife1": (0.20, 0.050, 0.12, 0.024, 0.15),     # chef's knife (as in the photo)
            "Knife2": (0.13, 0.030, 0.10, 0.020, 0.00)}     # utility knife (slimmer)
STEEL, BLACK, RIVET = (0.72, 0.74, 0.78), (0.04, 0.04, 0.05), (0.80, 0.80, 0.82)


def convex(poly):
    p = np.asarray(poly)
    q = np.roll(p, -1, 0) - p
    c = q[:, 0] * np.roll(q, -1, 0)[:, 1] - q[:, 1] * np.roll(q, -1, 0)[:, 0]
    assert (c > -1e-12).all(), "polygon must be convex and counter-clockwise"


def rounded_rect(x0, x1, y0, y1, r, n=5):
    pts = []
    for cx, cy, a0 in ((x1 - r, y1 - r, 0), (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180), (x1 - r, y0 + r, 270)):
        for a in np.deg2rad(np.linspace(a0, a0 + 90, n)):
            pts.append((cx + r * np.cos(a), cy + r * np.sin(a)))
    return pts


def circle(cx, cy, r, n=10):
    a = np.linspace(0, 2 * np.pi, n, endpoint=False)
    return list(zip(cx + r * np.cos(a), cy + r * np.sin(a)))


def blade_poly(L, W, tipx):
    """Counter-clockwise, y = 0 at the heel, tip at y = L. Spine (+x) straight then dropping to the tip, edge (-x) with a belly curve."""
    pts = [(-W / 2, 0.0), (W / 2, 0.0), (W / 2, 0.62 * L)]
    for s in np.linspace(0, 1, 7)[1:-1]:                 # gentle concave-free spine drop towards the tip
        pts.append((W / 2 + (tipx * W - W / 2) * s ** 1.5, 0.62 * L + (L - 0.62 * L) * s))
    pts.append((tipx * W, L))
    for s in np.linspace(0, 1, 9)[1:-1]:                 # belly: convex curve from the tip back to the edge line
        pts.append((tipx * W + (-W / 2 - tipx * W) * np.sin(s * np.pi / 2), L - 0.7 * L * (1 - np.cos(s * np.pi / 2))))
    pts.append((-W / 2, 0.3 * L))
    return pts


def extrude(poly, z0, z1, uv_box):
    """Closed prism of a convex CCW polygon; returns obj text. uv = polygon xy normalised to uv_box."""
    P = np.asarray(poly, float)
    n = len(P)
    (ux0, uy0), (ux1, uy1) = uv_box
    uv = np.c_[(P[:, 0] - ux0) / (ux1 - ux0), (P[:, 1] - uy0) / (uy1 - uy0)]
    lines = [f"v {x:.6f} {y:.6f} {z:.6f}" for z in (z0, z1) for x, y in P]
    lines += [f"vt {u:.5f} {v:.5f}" for u, v in uv]
    f = []
    for i in range(1, n - 1):                            # top (CCW seen from +z) and bottom
        f.append((n + 1, n + i + 1, n + i + 2))
        f.append((1, i + 2, i + 1))
    for i in range(n):                                   # sides, outward normals
        j = (i + 1) % n
        f.append((i + 1, j + 1, n + j + 1)); f.append((i + 1, n + j + 1, n + i + 1))
    for a, b, c in f:
        lines.append("f " + " ".join(f"{k}/{(k - 1) % n + 1}" for k in (a, b, c)))
    return "\n".join(lines) + "\n"


def texture(path, base, grain, seed):
    """Small fine-grained texture so stereo matching has something to lock onto (brushed steel / matte handle)."""
    from scipy.ndimage import gaussian_filter
    rng = np.random.default_rng(seed)
    n = gaussian_filter(rng.random((128, 128)), sigma=(0.6, grain)) - 0.5
    img = np.clip(np.array(base)[None, None] * (1 + 0.7 * n[..., None]) * 255, 0, 255).astype(np.uint8)
    Image.fromarray(img).save(path)


def build(name, L, W, HL, HW, tipx):
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    Z, zr = 0.0030, 0.0033                              # blade/handle z in [0, Z]; rivets slightly proud
    total = L + HL + 0.006
    y_off = -total / 2                                   # centre the bbox on y = 0 (blade heel at y_off + HL + 0.006)
    yh = y_off + HL + 0.006
    parts = []

    def add(poly, z1, rgb, seed, grain):
        convex(poly)
        i = len(parts)
        P = np.asarray(poly)
        box = ((P[:, 0].min() - 1e-9, P[:, 1].min() - 1e-9), (P[:, 0].max() + 1e-9, P[:, 1].max() + 1e-9))
        (out / f"part{i}.obj").write_text(extrude(poly, 0.0, z1, box))
        texture(out / f"part{i}.png", rgb, grain, seed)
        parts.append(dict(obj=f"part{i}.obj", texture=f"part{i}.png", rgba=[1, 1, 1, 1]))

    bl = [(x, y + yh) for x, y in blade_poly(L, W, tipx)]
    add(bl, Z, STEEL, 1, 0.2)                                                    # blade
    add(rounded_rect(-W / 2 * 0.62, W / 2 * 0.62, y_off + HL, yh, 0.0015), Z, STEEL, 2, 0.2)   # bolster
    add(rounded_rect(-HW / 2, HW / 2, y_off, y_off + HL, 0.006), Z, BLACK, 3, 1.0)            # handle
    for k in range(3):                                                           # rivets
        add(circle(0.0, y_off + HL * (0.2 + 0.3 * k), 0.0018), zr, RIVET, 4 + k, 0.6)
    man = dict(size=[W, total, zr], source=f"Knife/{name} (procedural, tools/make_knife_asset.py)", parts=parts)
    json.dump(man, open(out / "manifest.json", "w"), indent=1)
    print(name, "size_cm", np.round(np.array(man["size"]) * 100, 1), "parts", len(parts))


if __name__ == "__main__":
    for n, v in VARIANTS.items():
        build(n, *v)

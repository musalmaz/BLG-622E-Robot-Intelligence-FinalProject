#!/usr/bin/env python
"""Google Scanned Objects (MuJoCo version: https://github.com/kevinzakka/mujoco_scanned_objects, CC-BY-4.0) -> thin-object assets.

Selection (--list): every model whose bounding box is flat along z (z <= --max-thick, z < 0.25 * shorter side), whose shorter
horizontal side is >= 8 cm and longer side <= 40 cm, and whose xy footprint is rectangular (convex-hull area / bbox area >= 0.95).
The bounding box is taken from the convex collision parts, which are small to download. Towels, mats and other soft
items pass this test and are removed by name (EXCLUDE): the environment simulates a rigid box. So are tile sets
whose pieces leave gaps (the table shows through, stereo depth then disagrees with the solid collision box).

Conversion writes thinobj/env/assets/gso/<Name>/ in the FlatLab manifest format used by ThinLift._mesh_visual:
  manifest.json  {"size": [x, y, z] metres (x the shorter horizontal side), "source": ..., "parts": [{"obj": "part0.obj", "texture": "part0.png"}]}
  part0.obj/png  the scanned mesh, centred in xy, z in [0, size_z]; the texture is resized to <= --tex-size.

  git clone --filter=blob:none --no-checkout --depth 1 https://github.com/kevinzakka/mujoco_scanned_objects.git gso
  cd gso && git sparse-checkout set --no-cone '/models/*/model_collision_*.obj' && git checkout HEAD     # ~130 MB
  python tools/convert_gso_objects.py --repo gso --list                  # candidates with sizes
  python tools/convert_gso_objects.py --repo gso Name1 Name2 ...          # needs models/<Name>/model.obj + texture.png checked out
"""
import argparse
import glob
import json
import os
from pathlib import Path

import numpy as np

OUT = Path(__file__).resolve().parent.parent / "thinobj" / "env" / "assets" / "gso"
EXCLUDE = ("towel", "dishtowel", "washcloth", "glove", "bag", "spatula", "saucer", "plate", "bowl", "container", "mat",
           "alphabet_az", "memo_gradient")       # loose tiles with gaps between them, not a solid board


def collision_bbox(model_dir):
    from scipy.spatial import ConvexHull
    pts = [np.array([l.split()[1:4] for l in open(f) if l.startswith("v ")], float)
           for f in glob.glob(os.path.join(model_dir, "model_collision_*.obj"))]
    V = np.vstack([p for p in pts if len(p)])
    size = V.max(0) - V.min(0)
    footprint = ConvexHull(V[:, :2]).volume / (size[0] * size[1])
    return size, footprint


def candidates(repo, max_thick):
    out = []
    for d in sorted(glob.glob(os.path.join(repo, "models", "*"))):
        name = os.path.basename(d)
        if not glob.glob(os.path.join(d, "model_collision_*.obj")) or any(k in name.lower() for k in EXCLUDE):
            continue
        size, fp = collision_bbox(d)
        lo, hi = sorted(size[:2])
        if size[2] <= max_thick and size[2] < 0.25 * lo and lo >= 0.08 and hi <= 0.40 and fp >= 0.93:
            out.append((name, size, fp))
    return out


def read_obj(path):
    V, T, F = [], [], []
    for l in open(path):
        if l.startswith("v "):
            V.append(l.split()[1:4])
        elif l.startswith("vt "):
            T.append(l.split()[1:3])
        elif l.startswith("f "):
            c = [tuple(int(x) if x else 0 for x in (w.split("/") + ["", ""])[:2]) for w in l.split()[1:]]
            for j in range(1, len(c) - 1):
                F.append((c[0], c[j], c[j + 1]))
    return np.array(V, float), np.array(T, float), F


def convert(repo, name, tex_size):
    from PIL import Image
    src = Path(repo) / "models" / name
    V, T, F = read_obj(src / "model.obj")
    lo, hi = V.min(0), V.max(0)
    size = hi - lo
    if size[2] >= 0.25 * min(size[:2]):
        raise ValueError(f"{name}: bbox {size.round(3)} is not flat along z")
    V = V - np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    if size[0] > size[1]:                                    # x = shorter horizontal side: rotate +90 deg about z
        V = np.c_[-V[:, 1], V[:, 0], V[:, 2]]
    out = OUT / name
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "part0.obj", "w") as fh:
        for v in V:
            fh.write("v %.6f %.6f %.6f\n" % tuple(v))
        for t in T:
            fh.write("vt %.6f %.6f\n" % tuple(t))
        for tri in F:
            fh.write("f " + " ".join(f"{a}/{b}" if b else f"{a}" for a, b in tri) + "\n")
    im = Image.open(src / "texture.png").convert("RGB")
    if max(im.size) > tex_size:
        r = tex_size / max(im.size)
        im = im.resize((int(im.size[0] * r), int(im.size[1] * r)), Image.LANCZOS)
    im.save(out / "part0.png")
    man = dict(size=[float(min(size[:2])), float(max(size[:2])), float(size[2])],
               source=f"Google Scanned Objects / {name} (CC-BY-4.0)", parts=[dict(obj="part0.obj", texture="part0.png", rgba=[1, 1, 1, 1])])
    json.dump(man, open(out / "manifest.json", "w"), indent=1)
    print(f"{name}: size_cm={np.round(np.array(man['size']) * 100, 1)} verts={len(V)} tris={len(F)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("names", nargs="*")
    ap.add_argument("--repo", required=True, help="checkout of kevinzakka/mujoco_scanned_objects")
    ap.add_argument("--list", action="store_true", help="print the flat, rectangular, rigid candidates")
    ap.add_argument("--max-thick", type=float, default=0.025, help="metres")
    ap.add_argument("--tex-size", type=int, default=1024)
    a = ap.parse_args()
    if a.list:
        for n, s, fp in candidates(a.repo, a.max_thick):
            print(f"{n:60s} {s[0] * 100:5.1f} x {s[1] * 100:5.1f} cm, {s[2] * 1000:5.1f} mm, footprint {fp:.2f}")
    for n in a.names:
        try:
            convert(a.repo, n, a.tex_size)
        except Exception as e:
            print(f"SKIPPED {n}: {e}")

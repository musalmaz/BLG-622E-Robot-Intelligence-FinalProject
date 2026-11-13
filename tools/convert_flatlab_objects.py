#!/usr/bin/env python
"""Generic FlatLab (https://flatlab-web.github.io/, CC-BY-4.0) USD -> MuJoCo converter for rigid flat objects.

For every asset it writes thinobj/env/assets/flatlab/<Category>/<Name>/ with
  manifest.json   {"size": [x, y, z] metres, "parts": [{"obj": "part0.obj", "texture": "part0.png" | null, "rgba": [r,g,b,1]}]}
  partN.obj/png   one part per (mesh, material group); world transform baked in, metres, centred in xy, z in [0, size_z]
The shortest bounding-box axis must be z (all FlatLab flat objects are modelled lying down); x is the shorter horizontal side.

  python tools/convert_flatlab_objects.py Magazine Photo_Album Painting Cutting_Board        # all assets of the categories
  python tools/convert_flatlab_objects.py --only Magazine1 Painting2
Requires: pip install usd-core pillow
"""
import argparse
import json
import os
import urllib.parse
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image
from pxr import Usd, UsdGeom, UsdShade

HF = "https://huggingface.co"
REPO = "Hwsss/FlatLab-Asset"
OUT = Path(__file__).resolve().parent.parent / "thinobj" / "env" / "assets" / "flatlab"


def _ls(p):
    return json.load(urllib.request.urlopen(f"{HF}/api/datasets/{REPO}/tree/main/{urllib.parse.quote(p)}"))


def download(cat, name, tmp, max_size=40_000_000):
    def walk(p):
        for t in _ls(p):
            if t["type"] == "directory":
                walk(t["path"])
                continue
            dst = tmp / t["path"]
            if dst.exists() or ".metadata" in dst.parts or t["size"] > max_size:
                continue
            dst.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(f"{HF}/datasets/{REPO}/resolve/main/{urllib.parse.quote(t['path'])}", dst)
    walk(f"Flat-Object-Assets/{cat}/{name}")


def _material_info(mat, layer_dir):
    """-> (texture path | None, rgba). Handles UsdPreviewSurface/UsdUVTexture and OmniPBR (diffuse_texture)."""
    tex, rgb = None, [0.6, 0.6, 0.6]
    if mat is None:
        return tex, rgb
    for p in Usd.PrimRange(mat.GetPrim()):
        if not p.IsA(UsdShade.Shader):
            continue
        sh = UsdShade.Shader(p)
        for i in sh.GetInputs():
            n, v = i.GetBaseName(), i.Get()
            if v is None:
                continue
            if n in ("file", "diffuse_texture") and tex is None:
                path = getattr(v, "resolvedPath", "") or str(getattr(v, "path", v))
                tex = path if os.path.isabs(path) and os.path.exists(path) else str(Path(layer_dir) / str(getattr(v, "path", v)))
            elif n in ("diffuseColor", "diffuse_color_constant", "diffuse_tint") and len(v) == 3:
                rgb = [float(x) for x in v]
    return (tex if tex and os.path.exists(tex) else None), rgb


def convert(cat, name, tmp, tex_size):
    download(cat, name, tmp)
    usd = tmp / "Flat-Object-Assets" / cat / name / "simready_usd" / f"{name}.usd"
    stage = Usd.Stage.Open(str(usd))
    assert UsdGeom.GetStageUpAxis(stage) == "Z", f"{name}: up axis is not Z"
    mpu = UsdGeom.GetStageMetersPerUnit(stage)
    xc = UsdGeom.XformCache()
    parts = []                                            # (points(world,m), uvs(per tri-corner), tris, material)
    for prim in stage.Traverse():
        if not prim.IsA(UsdGeom.Mesh):
            continue
        m = UsdGeom.Mesh(prim)
        P = np.array(m.GetPointsAttr().Get(), float)
        M = np.array(xc.GetLocalToWorldTransform(prim))            # row-vector convention
        P = (np.c_[P, np.ones(len(P))] @ M)[:, :3] * mpu
        counts = np.array(m.GetFaceVertexCountsAttr().Get())
        idx = np.array(m.GetFaceVertexIndicesAttr().Get())
        pv = UsdGeom.PrimvarsAPI(prim).GetPrimvar("st")
        has_uv = bool(pv and pv.IsDefined() and pv.Get() is not None)
        if has_uv:
            uv = np.array(pv.Get(), float)
            uvi = np.array(pv.GetIndices()) if pv.IsIndexed() else None
            face_varying = pv.GetInterpolation() == "faceVarying"
        # per-face-corner arrays
        corner_pt = idx
        if has_uv:
            corner_uv = (uvi if uvi is not None else np.arange(len(idx))) if face_varying else None
            uv_corner = uv[corner_uv] if face_varying else uv[idx]
        else:
            uv_corner = np.zeros((len(idx), 2))
        starts = np.r_[0, np.cumsum(counts)[:-1]]
        # faces -> material group
        groups = {}
        subsets = UsdGeom.Subset.GetAllGeomSubsets(m)
        assigned = np.zeros(len(counts), bool)
        for s in subsets:
            fi = np.array(s.GetIndicesAttr().Get(), int)
            mat = UsdShade.MaterialBindingAPI(s.GetPrim()).ComputeBoundMaterial()[0]
            groups[("sub", s.GetPath().name)] = (fi, mat)
            assigned[fi] = True
        rest = np.nonzero(~assigned)[0]
        if len(rest):
            groups[("mesh", prim.GetPath().name)] = (rest, UsdShade.MaterialBindingAPI(prim).ComputeBoundMaterial()[0])
        for key, (fi, mat) in groups.items():
            vm, V, T, U = {}, [], [], []
            for f in fi:
                c = counts[f]; s0 = starts[f]
                ids = []
                for j in range(c):
                    k = (int(corner_pt[s0 + j]), tuple(np.round(uv_corner[s0 + j], 6)))
                    if k not in vm:
                        vm[k] = len(V); V.append(P[k[0]]); U.append(k[1])
                    ids.append(vm[k])
                for j in range(1, c - 1):
                    T.append((ids[0], ids[j], ids[j + 1]))
            if T:
                parts.append((np.array(V), np.array(U), T, mat, str(Path(str(stage.GetRootLayer().realPath)).parent)))
    allv = np.vstack([p[0] for p in parts])
    lo, hi = allv.min(0), allv.max(0)
    size = hi - lo
    if size[2] > min(size[0], size[1]) * 0.6:                 # thin axis must be z
        raise ValueError(f"{name}: bbox {size.round(3)} is not flat along z")
    centre = np.array([(lo[0] + hi[0]) / 2, (lo[1] + hi[1]) / 2, lo[2]])
    swap = size[0] > size[1]                                  # make x the shorter horizontal side
    out = OUT / cat / name
    out.mkdir(parents=True, exist_ok=True)
    man = dict(size=[float(min(size[0], size[1])), float(max(size[0], size[1])), float(size[2])], source=f"{cat}/{name}", parts=[])
    for i, (V, U, T, mat, layer_dir) in enumerate(parts):
        V = V - centre
        U = np.asarray(U, float)
        shift = np.floor(U.min(0))                                # MuJoCo needs texcoords in [0, 1]: shift whole tiles
        if np.all(U.max(0) - shift <= 1.0 + 1e-6):
            U = U - shift
        if swap:
            V = np.c_[-V[:, 1], V[:, 0], V[:, 2]]             # rotate +90 deg about z (keeps handedness, top face stays up)
        with open(out / f"part{i}.obj", "w") as fh:
            for v in V:
                fh.write("v %.6f %.6f %.6f\n" % tuple(v))
            for u in U:
                fh.write("vt %.6f %.6f\n" % tuple(u))
            for a, b, c in T:
                fh.write(f"f {a+1}/{a+1} {b+1}/{b+1} {c+1}/{c+1}\n")
            if np.ptp(V[:, 2]) < 0.02 * min(size[0], size[1]):   # single-layer sheet (e.g. painting image) may face down: also write the reversed winding
                for a, b, c in T:
                    fh.write(f"f {a+1}/{a+1} {c+1}/{c+1} {b+1}/{b+1}\n")
        tex, rgb = _material_info(mat, layer_dir)
        entry = dict(obj=f"part{i}.obj", texture=None, rgba=[*rgb, 1.0])
        if tex:
            im = Image.open(tex).convert("RGB")
            if max(im.size) > tex_size:
                r = tex_size / max(im.size)
                im = im.resize((max(1, int(im.size[0] * r)), max(1, int(im.size[1] * r))), Image.LANCZOS)
            im.save(out / f"part{i}.png")
            entry.update(texture=f"part{i}.png", rgba=[1, 1, 1, 1])
        man["parts"].append(entry)
    json.dump(man, open(out / "manifest.json", "w"), indent=1)
    print(f"{cat}/{name}: size_cm={np.round(np.array(man['size']) * 100, 1)} parts={len(parts)} "
          f"textured={sum(e['texture'] is not None for e in man['parts'])}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("categories", nargs="*")
    ap.add_argument("--only", nargs="*", default=None, help="asset names (e.g. Magazine1) instead of whole categories")
    ap.add_argument("--tmp", default="/tmp/flatlab_dl3")
    ap.add_argument("--tex-size", type=int, default=1024)
    a = ap.parse_args()
    tmp = Path(a.tmp)
    jobs = []
    for c in a.categories:
        jobs += [(c, t["path"].split("/")[-1]) for t in _ls(f"Flat-Object-Assets/{c}")]
    for n in a.only or []:
        jobs.append((n.rstrip("0123456789"), n))
    for c, n in jobs:
        try:
            convert(c, n, tmp, a.tex_size)
        except Exception as e:                                # keep going; report what was skipped
            print(f"SKIPPED {c}/{n}: {e}")

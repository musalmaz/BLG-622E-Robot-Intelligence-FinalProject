#!/usr/bin/env python
"""FlatLab (https://flatlab-web.github.io/, CC-BY-4.0) Book1-5 varliklarini MuJoCo'ya cevirir.
HuggingFace 'Hwsss/FlatLab-Asset' -> thinobj/env/assets/books/BookN/{cover.obj,pages.obj,cover.png,pages.png}
Gereksinim: pip install usd-core pillow.  Cikti metre cinsinden, kitap xy'de ortali, z in [0, 0.0175].
  python tools/convert_flatlab_books.py [--tmp DIR] [--tex-size 1024]
"""
import argparse
import json
import os
import urllib.request
from pathlib import Path

import numpy as np
from PIL import Image
from pxr import Usd, UsdGeom

HF = "https://huggingface.co"
REPO = "Hwsss/FlatLab-Asset"
OUT = Path(__file__).resolve().parent.parent / "thinobj" / "env" / "assets" / "books"


def _ls(p):
    return json.load(urllib.request.urlopen(f"{HF}/api/datasets/{REPO}/tree/main/{p}"))


def _download(book, tmp):
    def walk(p):
        for t in _ls(p):
            if t["type"] == "directory":
                walk(t["path"])
            else:
                dst = tmp / t["path"].replace("Flat-Object-Assets/Book/", "")
                if not dst.exists():
                    dst.parent.mkdir(parents=True, exist_ok=True)
                    urllib.request.urlretrieve(f"{HF}/datasets/{REPO}/resolve/main/{t['path']}", dst)
    walk(f"Flat-Object-Assets/Book/{book}")


def _write_obj(path, mesh, mpu):
    pts = np.array(mesh.GetPointsAttr().Get(), float) * mpu
    counts = np.array(mesh.GetFaceVertexCountsAttr().Get())
    idx = np.array(mesh.GetFaceVertexIndicesAttr().Get())
    st = UsdGeom.PrimvarsAPI(mesh.GetPrim()).GetPrimvar("st")
    uv = np.array(st.Get(), float)
    uvi = np.array(st.GetIndices()) if st.IsIndexed() else None
    interp = st.GetInterpolation()
    verts, vts, tris, seen, off = [], [], [], {}, 0

    def vid(pi, k):                    # (konum, uv) cifti -> benzersiz tepe
        ui = (uvi[k] if uvi is not None else k) if interp == "faceVarying" else pi
        key = (int(pi), int(ui))
        if key not in seen:
            seen[key] = len(verts)
            verts.append(pts[pi])
            vts.append(uv[ui])
        return seen[key]

    for c in counts:
        f = [vid(idx[off + j], off + j) for j in range(c)]
        for j in range(1, c - 1):
            tris.append((f[0], f[j], f[j + 1]))
        off += c
    with open(path, "w") as fh:
        for v in verts:
            fh.write("v %.6f %.6f %.6f\n" % tuple(v))
        for t in vts:
            fh.write("vt %.6f %.6f\n" % (t[0], t[1]))
        for a, b, c in tris:
            fh.write(f"f {a+1}/{a+1} {b+1}/{b+1} {c+1}/{c+1}\n")
    return np.array(verts)


def convert(book, tmp, tex_size):
    _download(book, tmp)
    stage = Usd.Stage.Open(str(tmp / book / "simready_usd" / f"{book}.usd"))
    mpu = UsdGeom.GetStageMetersPerUnit(stage)
    out = OUT / book
    out.mkdir(parents=True, exist_ok=True)
    tex = tmp / book / "simready_usd" / book / "SubUSDs" / "textures"
    cover_png = next(p for p in tex.glob("OV_Book_*.png"))
    for part, png in (("Cover", cover_png), ("Pages", tex / "OV_Create_Pages_BaseColor.png")):
        mesh = UsdGeom.Mesh(stage.GetPrimAtPath(f"/Root/{book}/{part}"))
        v = _write_obj(out / f"{part.lower()}.obj", mesh, mpu)
        im = Image.open(png).convert("RGB")
        if max(im.size) > tex_size:
            im = im.resize((tex_size, int(im.size[1] * tex_size / im.size[0])) if im.size[0] >= im.size[1]
                           else (int(im.size[0] * tex_size / im.size[1]), tex_size), Image.LANCZOS)
        im.save(out / f"{part.lower()}.png")
        print(book, part, "bbox", v.min(0).round(4), v.max(0).round(4))
    size = [0.22, 0.275, 0.0175]          # all Book1-5 share this bounding box
    json.dump(dict(size=size, source=book, parts=[dict(obj="cover.obj", texture="cover.png", rgba=[1, 1, 1, 1]),
                                                  dict(obj="pages.obj", texture="pages.png", rgba=[1, 1, 1, 1])]),
              open(out / "manifest.json", "w"), indent=1)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--tmp", default="/tmp/flatlab_dl")
    ap.add_argument("--tex-size", type=int, default=1024)
    a = ap.parse_args()
    for i in range(1, 6):          # Book1-5: kapak+sayfa mesh yapisi; Book6 tek mesh/farkli materyal, desteklenmiyor
        convert(f"Book{i}", Path(a.tmp), a.tex_size)

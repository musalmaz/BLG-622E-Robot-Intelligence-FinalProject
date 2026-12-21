#!/usr/bin/env python3
# Run with the Isaac venv python (pxr). Output: results/isaac/geometry/flatlab_rigid.txt
# Geometry of every rigid FlatLab object (mesh surface sampling, real asset units): extents, and on a 20x20 grid over the footprint
# (inner 16x16): top below the bbox top, bottom above the bbox bottom, local fill (top-bottom)/height. Flat slab: top 0, bottom 0, fill 1.
import os, sys, glob
import numpy as np
from pxr import Usd, UsdGeom
root = os.path.expanduser("~/musa_work/assets/FlatLab")
SOFT = {"Fabric", "Scarf", "Shorts", "Skirt", "Towel"}
rng = np.random.default_rng(0)
for cat in sorted(os.listdir(root)):
    if cat in SOFT or not os.path.isdir(os.path.join(root, cat)):
        continue
    for f in sorted(glob.glob(os.path.join(root, cat, "*.usd"))):
        st = Usd.Stage.Open(f); mpu = UsdGeom.GetStageMetersPerUnit(st) or 1.0
        pts = []
        for p in st.Traverse(Usd.TraverseInstanceProxies()):
            if not p.IsA(UsdGeom.Mesh): continue
            m = UsdGeom.Xformable(p).ComputeLocalToWorldTransform(Usd.TimeCode.Default())
            M = UsdGeom.Mesh(p); P0 = M.GetPointsAttr().Get()
            if not P0: continue
            V = np.array([tuple(m.Transform(v)) for v in P0])
            cnt = np.array(M.GetFaceVertexCountsAttr().Get()); ind = np.array(M.GetFaceVertexIndicesAttr().Get())
            o = 0; tris = []
            for c in cnt:
                fv = ind[o:o + c]; o += c
                tris += [(fv[0], fv[t], fv[t + 1]) for t in range(1, c - 1)]
            T = np.array(tris); a, b, cc = V[T[:, 0]], V[T[:, 1]], V[T[:, 2]]
            area = 0.5 * np.linalg.norm(np.cross(b - a, cc - a), axis=1)
            n = rng.multinomial(min(200000, 40 * len(T)), area / area.sum())
            k = np.repeat(np.arange(len(T)), n); r1, r2 = rng.random((2, len(k))); sq = np.sqrt(r1)
            pts.append((1 - sq)[:, None] * a[k] + (sq * (1 - r2))[:, None] * b[k] + (sq * r2)[:, None] * cc[k])
        P = np.concatenate(pts) * mpu * 1000          # mm
        ext = P.max(0) - P.min(0); kk = int(np.argmin(ext)); ax = [i for i in range(3) if i != kk]
        z = P[:, kk] - P[:, kk].min(); H = ext[kk]
        uv = (P[:, ax] - P[:, ax].min(0)) / ext[ax]; g = 20
        lin = np.minimum((uv * g).astype(int), g - 1); lin = lin[:, 0] * g + lin[:, 1]
        t1 = np.full(g * g, -np.inf); np.maximum.at(t1, lin, z); b1 = np.full(g * g, np.inf); np.minimum.at(b1, lin, z)
        ok = np.isfinite(t1).reshape(g, g)[2:-2, 2:-2]
        top = (H - t1.reshape(g, g)[2:-2, 2:-2])[ok]; bot = b1.reshape(g, g)[2:-2, 2:-2][ok]
        fill = (H - top - bot) / H
        sh = min(ext[ax[0]], ext[ax[1]])
        print(f"{cat}/{os.path.basename(f)[:-4]:18s} H/short {H/sh:.3f} | top below/H med {np.median(top)/H:.2f} p90 {np.percentile(top,90)/H:.2f} | "
              f"bottom above/H med {np.median(bot)/H:.2f} p90 {np.percentile(bot,90)/H:.2f} | fill med {np.median(fill):.2f} | cover {ok.mean():.2f}", flush=True)

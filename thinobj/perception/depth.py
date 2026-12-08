"""Gurultulu derinlik algisi: simulasyon derinligine stereo-benzeri gurultu ekler, masa duzlemini
RANSAC ile bulur, nesneyi simulasyon maskesiyle bolutler, kalinlik/poz/boyut tahmin eder.

Ayni `ObjectState` arayuzunu uretir (bkz. state.py). Masa kenari (edge_y) ve masa yuksekligi
kalibrasyondan bilinir kabul edilir; masa duzlemi yine de goruntuden tahmin edilir ve
kalinlik bu duzleme gore olculur.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np
from scipy import ndimage

from .state import ObjectState


@dataclass
class DepthCfg:
    width: int = 640
    height: int = 480
    camera: str = "stereo_left"
    sigma_disp_px: float = 0.25      # stereo eslestirme belirsizligi (piksel); sigma_z = z^2 / (f B) * sigma_d
    dropout: float = 0.0             # rastgele gecersiz piksel orani
    ransac_iters: int = 200
    ransac_thresh: float = 0.003     # m
    source: str = "noisy"             # noisy: sim derinligi + gurultu | sgbm: klasik stereo | ffs: Fast-FoundationStereo (ayri surec)
    stereo_block: int = 3
    stereo_mode: str = "3way"
    min_valid_frac: float = 0.5      # nesne piksellerinin bu orandan azi gecerliyse olcum reddedilir (stereo)
    mask_source: str = "sim"         # sim: simulasyon maskesi | rgb: egitilmis U-Net (sol kamera RGB'sinden; segnet.py)
    seg_weights: str = "data/seg_flatlab/segnet.pt"
    erode_px: int = 2                # kenar piksellerini ele (yan yuz / arka plan karisimi)
    # zor stereo sahneleri: sol/sag RGB cifti uzerinde goruntu bozulmalari (yalniz sgbm/ffs)
    light: float = 1.0               # isik seviyesi carpani (<1 karanlik)
    cam_noise: float = 0.0           # kamera okuma gurultusu (8-bit seviye, sol/sag bagimsiz)
    glare: float = 0.0               # nesne uzerinde doymus parlama lekesi (0..1 siddet; sol/sag farkli konumda)
    blur_px: float = 0.0             # odak disi: gaussian sigma (piksel)


def _geom_ids(env):
    """Nesne govdesine ait tum geom'lar (gorsel + temas)."""
    m = env.sim.model
    from thinobj.env.objects import object_geom_ids
    return object_geom_ids(m, env.cube_body_id)          # bendable sheets: every slat body


class PerceptionError(RuntimeError):
    pass


def _renderer(env, c: DepthCfg):
    """Algi icin ayri, onbellekli mujoco.Renderer. (robosuite'un sim.render'i adim araliklarinda
    belirlenimsiz cop derinlik/segmentasyon dondurdugu icin kullanilmiyor.)"""
    import mujoco
    model = env.sim.model._model
    r = getattr(env, "_percep_renderer", None)
    # env.reset() modeli yeniden yukledigi icin renderer modele baglanir; model degisince yeniden kurulur
    if r is None or r.model is not model or (r.height, r.width) != (c.height, c.width):
        if r is not None:
            r.close()
        r = mujoco.Renderer(model, c.height, c.width)
        env._percep_renderer = r
    return r


def render_rgbd(env, c: DepthCfg):
    """Doner: derinlik (m, optik eksen boyunca), nesne maskesi, gecerlilik maskesi. Goruntu duz."""
    r = _renderer(env, c)
    data = env.sim.data._data
    r.update_scene(data, camera=c.camera)
    r.enable_depth_rendering()
    depth = r.render().astype(np.float64)
    r.disable_depth_rendering()
    if c.mask_source == "rgb":                       # gercek RGB bolutleme: simulasyon segmentasyonu hic kullanilmaz
        from .segnet import get_model
        r.update_scene(data, camera=c.camera)
        mask = get_model(c.seg_weights).predict(r.render().copy())
    else:
        for attempt in range(4):                     # some processes get an uninitialised EGL buffer (IndexError in segid2output): retry, then rebuild the renderer
            r.enable_segmentation_rendering()
            try:
                seg = r.render()
                break
            except IndexError:
                if attempt == 3:
                    raise
                r.disable_segmentation_rendering()
                if attempt >= 1:
                    r.close()
                    env._percep_renderer = None
                    r = _renderer(env, c)
                r.update_scene(data, camera=c.camera)
                r.enable_segmentation_rendering()
        r.disable_segmentation_rendering()
        mask = (seg[..., 1] == 5) & np.isin(seg[..., 0], _geom_ids(env))     # [...,0]=id, [...,1]=tip (geom=5)
    ok = np.isfinite(depth) & (depth > 0)
    if mask.sum() < 50:
        raise PerceptionError(f"object mask empty/too small: {int(mask.sum())} px")
    return np.where(ok, depth, 0.0), mask, ok


def degrade_pair(L, R, mask, c: DepthCfg, rng):
    """Sol/sag RGB'ye isik, kamera gurultusu, odak disi ve parlama uygular (uint8 doner)."""
    if not (c.light != 1.0 or c.cam_noise > 0 or c.glare > 0 or c.blur_px > 0):
        return L, R
    out = []
    ys, xs = np.nonzero(mask)
    cy, cx = float(ys.mean()), float(xs.mean())
    yy, xx = np.mgrid[0:L.shape[0], 0:L.shape[1]]
    for k, im in enumerate((L, R)):
        x = im.astype(np.float32)
        if c.blur_px > 0:
            x = cv2.GaussianBlur(x, (0, 0), c.blur_px)
        x = x * c.light
        if c.glare > 0:        # yansima gorus acisina bagli: iki gorunumde farkli yerde
            gx, gy = cx + rng.uniform(-25, 25), cy + rng.uniform(-8, 8)
            g = np.exp(-(((xx - gx) / 28.0) ** 2 + ((yy - gy) / 12.0) ** 2))
            x = x + 255.0 * c.glare * g[..., None] * 1.5
        if c.cam_noise > 0:
            x = x + rng.normal(size=x.shape) * c.cam_noise
        out.append(np.clip(x, 0, 255).astype(np.uint8))
    return out[0], out[1]


def saturated(L, R, mask, depth0, f, B, near=6, grow=3):
    """Nesne ve yakin cevresindeki doymus (parlama) pikseller (sol goruntu cercevesinde): stereo eslestirme orada
    anlamsiz -> gecersiz. Sag goruntudeki doygunluk, benzetim derinligiyle bulunan disparite kadar kaydirilarak sola tasinir.
    (Dokusuz parlak masa tum goruntude doymus olabilir; masa icin gecerli bir sebep degil, bu yuzden yalniz nesne civari.)"""
    H, W = mask.shape
    satL = L.max(-1) >= 250
    satR = R.max(-1) >= 250
    disp = np.where(depth0 > 0, f * B / np.maximum(depth0, 1e-6), 0.0)
    u = np.arange(W)[None, :] - np.rint(disp).astype(int)
    satR_in_L = np.take_along_axis(satR, np.clip(u, 0, W - 1), axis=1) & (u >= 0)
    near_obj = ndimage.binary_dilation(mask, iterations=near)
    sat = (satL | satR_in_L) & near_obj
    return ndimage.binary_dilation(sat, iterations=grow)


def camera_pose(env, name: str):
    """Kamera konumu ve donusumu (dunya). MuJoCo kamerasi -z ekseni boyunca bakar."""
    m, d = env.sim.model, env.sim.data
    cid = m.camera_name2id(name)
    return d.cam_xpos[cid].copy(), d.cam_xmat[cid].reshape(3, 3).copy(), float(m.cam_fovy[cid])


def backproject(depth, R, p, fovy_deg, H, W):
    """Derinlik goruntusunu (H,W) dunya noktalarina cevirir -> (H,W,3)."""
    f = 0.5 * H / np.tan(np.deg2rad(fovy_deg) / 2)
    u, v = np.meshgrid(np.arange(W), np.arange(H))
    x = (u - (W - 1) / 2) / f * depth
    y = -(v - (H - 1) / 2) / f * depth
    cam = np.stack([x, y, -depth], -1)
    return cam @ R.T + p, f


def fit_plane_ransac(pts, iters, thresh, rng):
    """pts (N,3) -> (n, d) ile n.x + d = 0, n yukari (z>0). Inlier'larla son kucuk kareler."""
    best, best_in = None, -1
    N = len(pts)
    for _ in range(iters):
        a, b, c = pts[rng.integers(0, N, 3)]
        n = np.cross(b - a, c - a)
        nn = np.linalg.norm(n)
        if nn < 1e-12:
            continue
        n /= nn
        inl = np.abs(pts @ n - a @ n) < thresh
        k = int(inl.sum())
        if k > best_in:
            best_in, best = k, inl
    P = pts[best]
    ctr = P.mean(0)
    n = np.linalg.svd(P - ctr, full_matrices=False)[2][-1]
    if n[2] < 0:
        n = -n
    return n, -float(n @ ctr), best_in / N


def perceive_depth(env, c: DepthCfg | None = None, rng: np.random.Generator | None = None,
                   noise: bool = True) -> ObjectState:
    c = c or DepthCfg()
    rng = rng or np.random.default_rng()
    depth, mask, ok = render_rgbd(env, c)
    p, R, fovy = camera_pose(env, c.camera)
    f = 0.5 * c.height / np.tan(np.deg2rad(fovy) / 2)
    B = float(env.thin.stereo_baseline)
    valid = ok.copy()
    depth0 = depth
    if c.source in ("sgbm", "ffs"):
        from .stereo import StereoCfg, ffs_depth, sgbm_depth
        r = _renderer(env, c)
        def rgb(name):
            r.update_scene(env.sim.data._data, camera=name)
            return r.render().copy()
        match = ffs_depth if c.source == "ffs" else sgbm_depth
        Li, Ri = degrade_pair(rgb("stereo_left"), rgb("stereo_right"), mask, c, rng)
        depth, ok_s, _ = match(Li, Ri, f, B,
                               StereoCfg(block=c.stereo_block, mode=c.stereo_mode))
        valid &= ok_s & ~saturated(Li, Ri, mask, depth0, f, B)
    elif noise:
        sig = depth ** 2 / (f * B) * c.sigma_disp_px
        depth = depth + rng.normal(size=depth.shape) * sig
    if c.dropout > 0:
        valid &= rng.random(mask.shape) > c.dropout
    P, _ = backproject(depth, R, p, fovy, c.height, c.width)

    if c.source in ("sgbm", "ffs") and (mask & valid).sum() < c.min_valid_frac * mask.sum():
        raise PerceptionError(f"only {(mask & valid).sum()}/{int(mask.sum())} object pixels are valid")

    # masa duzlemi: nesne (genisletilmis) disinda, masa yuksekligine yakin noktalar
    grown = ndimage.binary_dilation(mask, iterations=6)
    near_table = np.abs(P[..., 2] - env.table_z) < 0.05
    tbl = near_table & ~grown & valid
    ys, xs = np.nonzero(tbl)
    if len(ys) > 4000:
        sel = rng.choice(len(ys), 4000, replace=False)
        ys, xs = ys[sel], xs[sel]
    n, d0, _ = fit_plane_ransac(P[ys, xs], c.ransac_iters, c.ransac_thresh, rng)

    # nesnenin ust yuzu: maske icinde kenardan uzak pikseller
    top = ndimage.binary_erosion(mask, iterations=c.erode_px) & valid
    if top.sum() < 10:
        top = mask & valid
    Pt = P[top]
    h = Pt @ n + d0                                  # masa duzlemine gore yukseklik
    thick = float(np.median(h))
    sig_t = float(1.4826 * np.median(np.abs(h - thick)) / np.sqrt(len(h)))

    # ayak izi: yalniz UST yuz pikselleri (yan yuzler goruntude ayak izini sisirir/kaydirir)
    in_mask = mask & valid
    hm = P[in_mask] @ n + d0
    mp = P[in_mask][hm > 0.5 * thick][:, :2].astype(np.float32)
    if len(mp) < 10:
        mp = P[in_mask][:, :2].astype(np.float32)
    (mcx, mcy), (mw, mh), mang = cv2.minAreaRect(mp)
    hull_area = float(cv2.contourArea(cv2.convexHull(mp)))
    fill = hull_area / max(mw * mh, 1e-9)            # kutu ~1.0, disk ~pi/4
    shape = "box" if fill > 0.9 else "disk"
    ctr = np.array([mcx, mcy])
    if shape == "disk":
        size = (float(np.sqrt(hull_area / np.pi)),)
        yaw = 0.0
        ctr = mp.mean(0)
    else:
        size = (mw / 2, mh / 2)
        yaw = float(np.deg2rad(mang))
        yaw = (yaw + np.pi / 2) % np.pi - np.pi / 2
    pos = np.array([ctr[0], ctr[1], env.table_z + thick / 2])
    return ObjectState(pos=pos, yaw=yaw, thickness=thick, shape=shape, size=size,
                       edge_y=float(env.table_full_size[1] / 2), table_z=env.table_z,
                       sigma_thickness=sig_t,
                       extra=dict(plane_n=n, mask_px=int(mask.sum()), fill=float(fill)))

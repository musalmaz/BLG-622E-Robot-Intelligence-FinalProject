"""Phase 9.2: scene features from one depth measurement (formulation §1, docs/faz9_yol_haritasi.md).

Like the Phase 3 pipeline (depth.py): the segmentation (which pixels are the object, which are fixtures) comes from the simulator, all
geometry comes from the measured depth (noisy simulator depth or stereo matching: SGBM / FFS). Output: thinobj.skills.SceneFeatures.

Measured: cross-section (flat | cylinder), shape (box | disk | plate | pen), pose (lying | upright), L, W, t, reachable edge height h_e,
centre, yaw / pen axis, plate rim (radius, height, wall thickness), holder (centre, radius, height), walls (side, distance, height),
edge_blocked (a fixture between the object and the free +y edge), clearance (nearest fixture point to the object footprint)."""
from __future__ import annotations

import cv2
import numpy as np

from thinobj.env.objects import object_geom_ids
from scipy import ndimage

from .depth import (DepthCfg, PerceptionError, _renderer, backproject, camera_pose, degrade_pair, fit_plane_ransac, saturated)

FIXTURE_PREFIX = ("wall_", "holder_")


def _body_geoms(env, pred):
    m = env.sim.model
    ids = [b for b in range(m.nbody) if pred(m.body_id2name(b) or "")]
    return np.nonzero(np.isin(m.geom_bodyid, ids))[0]


def _seg(env, r, cam):
    r.update_scene(env.sim.data._data, camera=cam)
    r.enable_segmentation_rendering()
    seg = r.render()
    r.disable_segmentation_rendering()
    return np.where(seg[..., 1] == 5, seg[..., 0], -1)


def pick_camera(env, c: DepthCfg):
    """The stereo pair (left camera name) that sees the most object pixels: the side pair, or the overhead pair when the scene has one."""
    m = env.sim.model
    cams = [c.camera] + [n for n in ("stereo_top_left",) if n in [m.camera_id2name(i) for i in range(m.ncam)]]
    if len(cams) == 1:
        return c.camera, {}
    r = _renderer(env, c)
    ids = object_geom_ids(m, env.cube_body_id)
    px = {cam: int(np.isin(_seg(env, r, cam), ids).sum()) for cam in cams}
    return max(px, key=px.get), px


def measure(env, c: DepthCfg, rng):
    """One depth measurement -> world points, validity, object mask, fixture mask (per fixture body name), table plane."""
    r = _renderer(env, c)
    data = env.sim.data._data
    r.update_scene(data, camera=c.camera)
    r.enable_depth_rendering()
    depth = r.render().astype(np.float64)
    r.disable_depth_rendering()
    gid = _seg(env, r, c.camera)
    obj = np.isin(gid, object_geom_ids(env.sim.model, env.cube_body_id))
    fix_ids = _body_geoms(env, lambda n: n.startswith(FIXTURE_PREFIX))
    fixture = np.isin(gid, fix_ids)
    m = env.sim.model
    fix_body = np.full(gid.shape, "", dtype=object)
    for g in fix_ids:
        fix_body[gid == g] = m.body_id2name(int(m.geom_bodyid[g]))
    ok = np.isfinite(depth) & (depth > 0)
    if obj.sum() < 30:
        raise PerceptionError(f"object mask empty/too small: {int(obj.sum())} px")
    p, R, fovy = camera_pose(env, c.camera)
    f = 0.5 * c.height / np.tan(np.deg2rad(fovy) / 2)
    B = float(env.thin.stereo_baseline)
    valid = ok.copy()
    depth0 = depth
    if c.source in ("sgbm", "ffs"):
        from .stereo import StereoCfg, ffs_depth, sgbm_depth

        def rgb(name):
            r.update_scene(data, camera=name)
            return r.render().copy()
        match = ffs_depth if c.source == "ffs" else sgbm_depth
        Li, Ri = degrade_pair(rgb(c.camera), rgb(c.camera.replace("left", "right")), obj, c, rng)
        depth, ok_s, _ = match(Li, Ri, f, B, StereoCfg(block=c.stereo_block, mode=c.stereo_mode))
        valid &= ok_s & ~saturated(Li, Ri, obj, depth0, f, B)
    elif c.source == "noisy":
        depth = depth + rng.normal(size=depth.shape) * depth ** 2 / (f * B) * c.sigma_disp_px
    P, _ = backproject(depth, R, p, fovy, c.height, c.width)
    if (obj & valid).sum() < c.min_valid_frac * obj.sum():
        raise PerceptionError(f"only {(obj & valid).sum()}/{int(obj.sum())} object pixels are valid")
    grown = ndimage.binary_dilation(obj | fixture, iterations=6)
    tbl = (np.abs(P[..., 2] - env.table_z) < 0.05) & ~grown & valid
    ys, xs = np.nonzero(tbl)
    if len(ys) > 4000:
        sel = rng.choice(len(ys), 4000, replace=False)
        ys, xs = ys[sel], xs[sel]
    n, d0, _ = fit_plane_ransac(P[ys, xs], c.ransac_iters, c.ransac_thresh, rng)
    return dict(P=P, valid=valid, obj=obj, fixture=fixture, fix_body=fix_body, n=n, d0=d0)


def _robust_max(h, q=97):
    return float(np.percentile(h, q)) if len(h) else 0.0


def _wrap_pi(a):
    return float((a + np.pi / 2) % np.pi - np.pi / 2)


def object_features(env, M, holder=None):
    """Object geometry from its measured points. Returns a dict of SceneFeatures fields."""
    P, n, d0 = M["P"], M["n"], M["d0"]
    sel = ndimage.binary_erosion(M["obj"], iterations=1) & M["valid"]
    if sel.sum() < 20:
        sel = M["obj"] & M["valid"]
    Q = P[sel]
    h = Q @ n + d0
    keep = h > 0.0005                                         # drop table-level mixed pixels at the silhouette
    Q, h = Q[keep], h[keep]
    if len(Q) < 10:
        raise PerceptionError("too few object points above the table")
    hmax = _robust_max(h)
    xy = Q[:, :2].astype(np.float32)
    (cx, cy), (w0, h0), ang = cv2.minAreaRect(xy)
    long_, short = max(w0, h0), min(w0, h0)
    yaw_long = _wrap_pi(np.deg2rad(ang) + (np.pi / 2 if h0 > w0 else 0.0))      # direction of the long side
    out = dict(pos=(float(cx), float(cy), env.table_z + hmax / 2))
    if holder is not None and hmax > holder["height"] * 0.8:
        # upright pen in a holder: 3D principal axis of the visible part, exposed length above the rim
        ctr = Q.mean(0)
        axis = np.linalg.svd(Q - ctr, full_matrices=False)[2][0]
        axis = axis if axis[2] > 0 else -axis
        # the tip is only a few pixels: take the extreme point along the axis (99.5th percentile of the projection), not a height
        # percentile of all points (the 97th cut ~7 mm off the exposed length)
        s_ax = (Q - ctr) @ axis
        tip = ctr + axis * float(np.percentile(s_ax, 99.5))
        h_tip = float(tip @ n + d0)
        # diameter: spread of the points across the lean plane (horizontal, perpendicular to the axis). The footprint's short side
        # (used first) is the projection of the tilted pen, 12-30 mm for an 8-10 mm pen, and broke the grasp check (false `miss`).
        cdir = np.cross(axis, [0.0, 0.0, 1.0])
        cdir = cdir / max(np.linalg.norm(cdir), 1e-9)
        pc = (Q - ctr) @ cdir
        diam = float(np.clip(np.percentile(pc, 97) - np.percentile(pc, 3), 0.002, 0.03))
        out.update(shape="pen", cross_section="cylinder", pose="upright", h_e=float(h_tip - holder["height"]),
                   L=float(hmax), W=diam, t=diam, yaw=float(np.arctan2(axis[1], axis[0])),
                   extra={"axis": [float(v) for v in axis], "tilt_deg": float(np.degrees(np.arccos(np.clip(axis[2], -1, 1)))),
                          "top": [float(v) for v in tip]})
        out["pos"] = (float(holder["center"][0]), float(holder["center"][1]), env.table_z + holder["height"])
        return out
    med = float(np.median(h))
    if long_ > 3.0 * short and hmax > 0.5 * short and short < 0.03:
        # elongated and about as tall as it is wide: a lying rod (a flat strip is elongated but much lower than its width)
        d = hmax
        out.update(shape="pen", cross_section="cylinder", pose="lying", h_e=float(d), L=float(long_), W=float(d), t=float(d),
                   yaw=_wrap_pi(yaw_long - np.pi / 2), extra={"axis_yaw": float(yaw_long)})
        out["pos"] = (float(cx), float(cy), env.table_z + d / 2)
        return out
    rim = h > 0.5 * hmax
    # raised rim (plate): the outer band of the footprint is clearly higher than its centre. (A "high points form a thin ring" test,
    # used first, missed the service plate whose rising rim covers ~70% of the area: all 30 SGBM plates were read as 17 mm disks.)
    (pcx, pcy), R = cv2.minEnclosingCircle(xy)
    rr0 = np.hypot(Q[:, 0] - pcx, Q[:, 1] - pcy)
    inner, outer = h[rr0 < 0.35 * R], h[(rr0 > 0.8 * R) & (rr0 < 0.97 * R)]
    dish = len(inner) > 10 and len(outer) > 10 and float(np.median(outer) - np.median(inner)) > 0.006
    if dish:
        ring_r = np.hypot(Q[rim, 0] - pcx, Q[rim, 1] - pcy)
        rim_t = float(np.clip(np.percentile(ring_r, 95) - np.percentile(ring_r, 5), 0.002, 0.01)) if rim.sum() > 10 else 0.003
        base = float(np.median(h[~rim])) if (~rim).sum() > 10 else med
        # rim slope: height vs radius over the outer part of the plate (the rising rim), least squares
        rr = np.hypot(Q[:, 0] - pcx, Q[:, 1] - pcy)
        band = (rr > 0.62 * R) & (rr < 0.95 * R)
        slope = float(np.arctan(max(np.polyfit(rr[band], h[band], 1)[0], 0.0))) if band.sum() > 20 else float(np.deg2rad(20))
        out.update(shape="plate", cross_section="flat", pose="lying", h_e=float(hmax), L=float(2 * R), W=float(2 * R), t=base,
                   yaw=0.0, extra={"rim_radius": float(R - rim_t / 2), "rim_t": rim_t, "rim_height": float(hmax),
                                   "plate_radius": float(R), "rim_slope": slope})
        out["pos"] = (float(pcx), float(pcy), env.table_z + hmax / 2)
        return out
    # flat box / disk: the top face (as depth.py): footprint of the points above half the thickness
    t = med
    top = Q[h > 0.5 * t][:, :2].astype(np.float32)
    top = top if len(top) >= 10 else xy
    (cx, cy), (w0, h0), ang = cv2.minAreaRect(top)
    hull = float(cv2.contourArea(cv2.convexHull(top)))
    fill = hull / max(w0 * h0, 1e-9)
    if fill > 0.9:
        hx, hy = w0 / 2, h0 / 2
        yaw = _wrap_pi(np.deg2rad(ang))
        out.update(shape="box", L=2 * max(hx, hy), W=2 * min(hx, hy), yaw=yaw,
                   extra={"short_axis": "x" if hx <= hy else "y", "size": [float(hx), float(hy)]})
    else:
        r = float(np.sqrt(hull / np.pi))
        cx, cy = top.mean(0)
        out.update(shape="disk", L=2 * r, W=2 * r, yaw=0.0, extra={"size": [r]})
    out.update(cross_section="flat", pose="lying", h_e=float(t), t=float(t), pos=(float(cx), float(cy), env.table_z + t / 2))
    return out


def fixture_features(env, M):
    """Holder (a ring around the object) and walls from the fixture points."""
    P, n, d0 = M["P"], M["n"], M["d0"]
    fb, ok = M["fix_body"], M["valid"] & M["fixture"]
    holder, walls = None, []
    names = sorted({b for b in fb[ok] if b})
    hold = [b for b in names if b.startswith("holder_")]
    if hold:
        sel = ok & np.isin(fb, hold)
        Q = P[sel]
        hh = Q @ n + d0
        top = Q[hh > _robust_max(hh) - 0.01]
        (hx, hy), R = cv2.minEnclosingCircle(top[:, :2].astype(np.float32))
        # rim height: median of the top band. A high percentile is pulled up 3-7 mm by stereo outliers at the rim edges.
        band = hh[hh > np.percentile(hh, 95) - 0.008]
        holder = dict(center=(float(hx), float(hy)), radius=float(R), height=float(np.median(band)))
    for b in names:
        if not b.startswith("wall_"):
            continue
        Q = P[ok & (fb == b)]
        if len(Q) < 20:
            continue
        hh = Q @ n + d0
        walls.append(dict(name=b, height=_robust_max(hh), pts=Q[:, :2]))
    return holder, walls


def scene_features(env, c: DepthCfg, rng, source=""):
    from dataclasses import replace
    from ..skills.base import SceneFeatures
    cam, px = pick_camera(env, c)
    try:
        M = measure(env, replace(c, camera=cam), rng)
    except PerceptionError:
        # the best view failed (e.g. too few valid stereo pixels): fall back to the other pair if it sees the object at all
        others = [k for k, v in sorted(px.items(), key=lambda kv: -kv[1]) if k != cam and v >= 30]
        if not others:
            raise
        cam = others[0]
        M = measure(env, replace(c, camera=cam), rng)
    holder, walls = fixture_features(env, M)
    o = object_features(env, M, holder)
    edge_y = float(env.table_full_size[1] / 2)
    cx, cy = o["pos"][0], o["pos"][1]
    # rearmost point (-y) of the measured footprint: sets the edge-slide pusher start
    Q = M["P"][M["obj"] & M["valid"]]
    back = float(cy - np.percentile(Q[:, 1], 2)) if len(Q) else o["L"] / 2
    wall_out, blocked, clear = [], False, None
    r_obj = o["L"] / 2
    for w in walls:
        d = np.hypot(w["pts"][:, 0] - cx, w["pts"][:, 1] - cy)
        dmin = float(d.min())
        wy = float(np.median(w["pts"][:, 1]))
        between = (w["pts"][:, 1] > cy) & (np.abs(w["pts"][:, 0] - cx) < r_obj)
        if between.mean() > 0.3 and wy > cy:
            blocked = True
        wall_out.append(dict(name=w["name"], dist=dmin, height=w["height"]))
        clear = dmin - r_obj if clear is None else min(clear, dmin - r_obj)
    if holder is not None:
        wall_out.append(dict(name="holder", dist=holder["radius"], height=holder["height"]))
    extra = dict(o.get("extra", {}))
    extra["camera"] = cam
    extra["view_px"] = px
    if holder is not None:
        extra["holder"] = holder
    return SceneFeatures(shape=o["shape"], cross_section=o["cross_section"], pose=o["pose"], L=float(o["L"]), W=float(o["W"]),
                         t=float(o["t"]), h_e=float(o["h_e"]), pos=o["pos"], yaw=float(o["yaw"]), d_edge=float(edge_y - cy),
                         back_extent=back, edge_y=edge_y, edge_blocked=blocked, walls=wall_out,
                         clearance=None if clear is None else float(clear), source=source, extra=extra)

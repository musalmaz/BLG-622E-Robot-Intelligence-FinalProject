"""The camera pair finds its own pose from the table it sees: position and rotation (6 numbers) that put the stereo points of the table top on
the known table plane and the visible front border (y = edge_y) on the known border, starting from the calibrated pose. Uses the two rgb images,
the object mask and the table's size and place; no simulator truth.
298 saved scenes with a calibration error of 3 mm and 0.3 deg (sd per axis), error of a table point near the border: across the border 4.7 -> 0.2 mm
rms (max 1.0), along it 9.0 -> 3.1 mm. Without error it moves such a point by
0.3 mm at most across the border (248 scenes). Not used with the camera above the pen holder: it made that pose worse. The far border is not used: a line of the floor just behind it was taken for it (along: 14.6 mm)."""
import cv2
import numpy as np
from scipy import ndimage
from scipy.optimize import least_squares

from perception import backproject, sgbm_depth

PRIOR = (np.deg2rad(0.6), 0.006)            # sd per axis of the pose error expected before the correction
STEP = 0.0005


def _project(X, R, p, f, W, H):
    q = (X - p) @ R
    return np.stack([(W - 1) / 2 - f * q[..., 0] / q[..., 2], (H - 1) / 2 + f * q[..., 1] / q[..., 2]], -1)


def _border(img, R, p, f, edge_y, tz, half_x, span):
    """Image points of the visible table border within span (m) of where it is believed: the straight line with the most colour steps"""
    H, W = img.shape[:2]
    t, off = np.linspace(-half_x, half_x, 145), np.arange(-span, span + 1e-9, STEP)
    X = np.zeros((len(t), len(off), 3))
    X[..., 0], X[..., 1], X[..., 2] = t[:, None], edge_y + off, tz
    q = _project(X, R, p, f, W, H).astype(np.float32)
    ok = ((q > 2) & (q < [W - 3, H - 3])).all((1, 2))
    if ok.sum() < 30:
        return None
    q, t, n = q[ok], t[ok], int(ok.sum())
    V = cv2.remap(cv2.GaussianBlur(img, (0, 0), 0.8).astype(np.float32), q[..., 0], q[..., 1], cv2.INTER_LINEAR)
    k = max(int(round(1.5 / (np.linalg.norm(q[:, -1] - q[:, 0], axis=1).mean() / (len(off) - 1)))), 1)      # colour step over 3 px
    if len(off) < 4 * k:
        return None
    g = np.linalg.norm(V[:, 2 * k:] - V[:, :-2 * k], axis=-1)
    I, J = np.nonzero((g > 20) & (g >= ndimage.maximum_filter1d(g, 2 * k + 1, axis=1)))
    if len(I) < 30:
        return None
    c, w, tt = off[J + k], np.minimum(g[I, J], 80), t[I]
    rng, best, bi = np.random.default_rng(0), 0.0, None
    for a, b in rng.integers(0, len(tt), (600, 2)):
        if abs(tt[a] - tt[b]) < 0.15:
            continue
        m = (c[b] - c[a]) / (tt[b] - tt[a])
        if abs(m) > 0.03:
            continue
        i = abs(c - c[a] - m * (tt - tt[a])) < 0.0012
        if w[i].sum() > best:
            best, bi = w[i].sum(), i
    if bi is None or len(set(I[bi])) < 0.4 * n:
        return None
    out = []
    for i, j in zip(I[bi], J[bi]):                          # centre of the step
        a = np.arange(max(j - k, 0), min(j + k + 1, g.shape[1]))
        s = np.average(a, weights=g[i, a]) + k
        f0 = int(s)
        out.append(q[i, f0] + (s - f0) * (q[i, min(f0 + 1, len(off) - 1)] - q[i, f0]))
    return np.array(out)


def register(L, Rr, busy, s, f, R0, pL, pR, edge_y, tz, half_x):
    """busy: mask of what stands on the table (left image). -> (R, left position, right position, info), or None if the border is not seen"""
    H, W = L.shape[:2]
    c0, b = (np.asarray(pL) + np.asarray(pR)) / 2, s.baseline / 2
    dep, ok, disp = sgbm_depth(L, Rr, f, s.baseline, s)
    P = backproject(dep, R0, np.asarray(pL), f, H, W)
    ok = ok & ~ndimage.binary_dilation(busy, iterations=6) & (abs(P[..., 2] - tz) < 0.04) & (abs(P[..., 1]) < edge_y - 0.03) & (abs(P[..., 0]) < half_x - 0.04)
    ys, xs = np.nonzero(ok)
    if len(ys) < 300:
        return None
    k = np.random.default_rng(0).choice(len(ys), min(1500, len(ys)), replace=False)
    ray, dd = backproject(np.ones((H, W)), np.eye(3), np.zeros(3), f, H, W)[ys[k], xs[k]], disp[ys[k], xs[k]]

    def pose(x):
        return cv2.Rodrigues(np.asarray(x[:3], float))[0] @ R0, c0 + x[3:]
    x, border = np.zeros(6), np.array([[-0.75 * half_x, edge_y, tz], [0.75 * half_x, edge_y, tz]])
    for span in (0.03, 0.012, 0.008):
        R, c = pose(x)
        seen = [(sgn, e) for im, sgn in ((L, -1), (Rr, 1)) if (e := _border(im, R, c + sgn * b * R[:, 0], f, edge_y, tz, half_x - 0.04, span)) is not None]
        if not seen:
            return None

        def res(x):
            R, c = pose(x)
            d = f * s.baseline / ((tz - (c - b * R[:, 0])[2]) / (ray @ R.T)[:, 2])
            out = [x[:3] / PRIOR[0], x[3:] / PRIOR[1], np.clip((d - dd) / 0.5, -6, 6) * np.sqrt(30 / len(dd))]
            for sgn, e in seen:
                u, v = _project(border, R, c + sgn * b * R[:, 0], f, W, H)
                n = np.array([-(v - u)[1], (v - u)[0]]) / np.linalg.norm(v - u)
                out.append((e - u) @ n / 0.4 * np.sqrt(30 / len(e)))
            return np.concatenate(out)
        x = least_squares(res, x, loss="soft_l1").x
    if (abs(x) > 4 * np.repeat(PRIOR, 3)).any():             # not a calibration error
        return None
    R, c = pose(x)
    return R, c - b * R[:, 0], c + b * R[:, 0], dict(reg_deg=np.rad2deg(x[:3]).round(3).tolist(), reg_mm=(1000 * x[3:]).round(2).tolist(), reg_views=len(seen))


def apply(rig, busy):
    """Correct the pose the robot believes (rig.R, rig.cams) from the current images; always starts from the calibrated pose -> info"""
    if not hasattr(rig, "calibrated"):
        rig.calibrated = (rig.R.copy(), dict(rig.cams))
    R0, cams = rig.calibrated
    im = [np.asarray(rig.ann[k + "_rgb"].get_data())[..., :3].copy() for k in ("left", "right")]
    c = rig.env.cfg
    r = register(*im, busy, rig.s, rig.f_px, R0, cams["left"][1], cams["right"][1], rig.env.edge_y, c.table_z, c.table_size[0] / 2)
    if r is None:
        rig.R, rig.cams = R0, dict(cams)
        return dict(reg_views=0)
    rig.R, rig.cams = r[0], dict(left=(cams["left"][0], r[1]), right=(cams["right"][0], r[2]))
    return r[3]

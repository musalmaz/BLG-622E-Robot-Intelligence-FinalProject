"""Is the way over the near table edge free, and what to do if not (docs/isaac_kenarsiz_notlar.md). Camera and robot measurements only.
  barrier()       height of what stands between the object and the near edge (wall, tray rim), from the stereo pair
  pinch_closed()  skill A for a closed edge: if the hand would hit a high barrier, the object is first dragged away from it
Must be imported after SimulationApp has started (or with its modules blocked, as tools/eval_barrier.py)."""
import numpy as np

import skill_c as C
import skills_ab as S
from perception import PerceptionError, backproject, sgbm_depth
from skill_c import R_DOWN

CLOSED_H = 0.015                 # m: higher than this is in the way of the push. Measured: bare tables <= 2-3 mm, tray rim and low wall 30 mm
HAND_LOW = 0.045                 # m: a lower barrier passes under the palm when the finger tips are on the table (tried: 45 mm free, 60 mm hit)
HAND_X, HAND_Y = 0.105, 0.035    # half extents of the hand along and across the closing direction
MARGIN, BIN = 0.010, 0.01
PEAK = 0.3                       # share of a bin's points at one height (8 mm); wrong stereo points behind the edge are spread out
DRAG_PRESS, DRAG_ROUNDS, DRAG_MORE = 0.004, 3, 0.008          # DRAG_MORE: the object lags a few mm behind the fingers


def barrier(rig, mask):
    """-> (height m, y of its inner side) in the strip between the object and 1 cm behind the near edge (further out the floor gave wrong heights). 1 cm bins: wrong stereo points at the
    border reach 100 mm"""
    env, s = rig.env, rig.s
    L, Rr = rig.capture()[:2]
    d, ok, _ = sgbm_depth(L, Rr, rig.f_px, s.baseline, s)
    P = backproject(np.where(ok, d, 0.0), rig.R, rig.cams["left"][1], rig.f_px, s.height, s.width)
    # the object's outline on the table plane from the camera rays of its mask: stereo points at its border land up to 8 cm off
    cam = np.asarray(rig.cams["left"][1])
    ray = backproject(np.ones((s.height, s.width)), rig.R, cam, rig.f_px, s.height, s.width)[mask] - cam
    fp = cam + ((env.cfg.table_z - cam[2]) / ray[:, 2])[:, None] * ray
    if len(fp) < 50:
        return float("nan"), float("nan")
    x0, y0 = np.median(fp[:, 0]), np.percentile(fp[:, 1], 99) + 0.008
    h = P[..., 2] - env.cfg.table_z
    g = ok & ~mask & (abs(P[..., 0] - x0) < 0.10) & (P[..., 1] > y0) & (P[..., 1] < env.edge_y + BIN) & (h < 0.2)
    y, h = P[..., 1][g], h[g]
    best, at = 0.0, float("nan")
    for a in np.arange(env.edge_y, y0 - BIN, -BIN):
        i = (y >= a) & (y < a + BIN)
        if i.sum() > 25:
            m = float(np.median(h[i]))
            best = max(best, m) if m <= CLOSED_H else best
            v = h[i & (h > CLOSED_H)]
            if len(v) > 25:                                       # a wall or rim: many points at one height
                n, e = np.histogram(v, np.arange(CLOSED_H, 0.2, 0.004))
                n = n[:-1] + n[1:]
                k = int(n.argmax())
                if n[k] > PEAK * i.sum():
                    best, at = max(best, float(np.median(v[(v >= e[k]) & (v < e[k + 2])]))), a
    return best, at


def _missing(feat, y_bar):
    """How far the object has to move away from the barrier so that the hand, closed on it, does not reach over the barrier (m)"""
    xy, phi, _, _ = S.pinch_geometry(feat)
    return float(xy[1] + HAND_X * abs(np.sin(phi)) + HAND_Y * abs(np.cos(phi)) + MARGIN - y_bar)


def drag_away(ctx, dist):
    """Press on the middle of the object with closed fingers and drag it by dist away from the near edge"""
    env, c, tz = ctx.env, ctx.cfg, ctx.env.cfg.table_z
    px, py = ctx.feat.pos[:2]
    top = tz + max(c.transit_dz, ctx.feat.thickness + 0.03)
    cur = env.tcp()[0]
    ok = yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], top)]), C.cur_R(ctx), 1.0, tol=0.01, max_steps=150)
    ok = ok and (yield from C.move(ctx, np.array([px, py, top]), R_DOWN, 1.0, tol=0.006, max_steps=300))
    if not ok:
        return False
    env.tare()
    z = env.tcp()[0][2]
    for _ in range(200):
        if env.touching(S.TOUCH_N):
            break
        z = max(z - (S.SLOW_STEP if z - S.TIP_BELOW_TCP - tz < 0.012 else S.DESCEND_STEP), tz + S.TIP_BELOW_TCP - 0.004)
        env.step(np.array([px, py, z]), R_DOWN, 1.0, speed=0.3)
        yield
    else:
        return False
    zp, dz, y = env.tcp()[0][2] - DRAG_PRESS, DRAG_PRESS, env.tcp()[0][1]
    y_end = y - dist
    while y > y_end or dz > DRAG_PRESS / 2 and env.f_ext < 10:
        over = env.f_ext - 40.0                                           # N, as the press limit of skill L
        dz = min(dz + 0.001 + 5e-5 * over, 0.02) if over > 0 else max(dz - 0.0005, 0.0)
        y = max(y - 0.002, y_end) if dz < DRAG_PRESS or over > 0 else y
        env.step(np.array([px, y, zp + dz]), R_DOWN, 1.0, speed=c.push_speed)
        yield
    cur = env.tcp()[0]
    yield from C.move(ctx, np.array([cur[0], cur[1], top]), C.cur_R(ctx), 1.0, tol=0.01, max_steps=150)
    yield from C.move(ctx, ctx.start, R_DOWN, 1.0, tol=0.02, max_steps=200)          # out of the cameras' view of the object
    return True


def pinch_closed(env, rig, seed, asset, h_bar, y_bar, on_step=None, retries=2):
    """-> result row of skill A. The 7 mm limit of skill A is not used: with the force estimate the finger tips reach the table"""
    ctx, drags = S.SCtx(env, rig, "sgbm", seed), []
    ctx.start = env.tcp()[0].copy()
    fail = lambda why: dict(success=bool(env.success()), believed=False, result=why, steps=env.steps, retries=0, log=[], drag_mm=drags)
    short, flat = S.H_MIN_SHORT, S.H_MIN_FLAT
    S.H_MIN_SHORT, S.H_MIN_FLAT = (), 0.0
    try:
        for k in range(DRAG_ROUNDS + 1):
            try:
                ctx.feat = ctx.measure()
            except PerceptionError:
                return fail("fail:perception")
            why = S.applicable("direct_pinch", ctx.feat)
            if why:
                return fail("fail:infeasible:" + ",".join(why))
            need = _missing(ctx.feat, y_bar) if h_bar > HAND_LOW else 0.0
            if need <= 0.002:
                break
            if k == DRAG_ROUNDS:
                return fail("fail:drag_short")
            drags.append(round(1000 * need, 1))
            gen = drag_away(ctx, need + DRAG_MORE)
            try:
                while True:
                    next(gen)
                    if on_step:
                        on_step(env)
                    if env.safety_reason:
                        for _ in C.retreat(ctx):
                            pass
                        return fail(f"safety:{env.safety_reason}")
            except StopIteration as e:
                if not e.value:
                    return fail("fail:drag")
        r = S.run_skill_episode(env, rig, "direct_pinch", seed, asset, max_retries=retries, max_steps=env.steps + 2400, on_step=on_step, reset=False)
        return dict(r, drag_mm=drags)
    finally:
        S.H_MIN_SHORT, S.H_MIN_FLAT = short, flat

"""Learned edge-pinch skill L for thin objects, flat or not (docs/isaac_nonflat_notlar.md).

One parametrised primitive, the motion of skill C: push the object over the free table edge, re-measure, pinch the overhang with a
horizontal hand from beyond the edge, lift. What C fixes by rule (push at the back face 1 mm above the table, overhang 20 mm, grip at
half the thickness, tips at the table edge) and push_rim fixes for plates (press on the plate centre and drag, grip at 0.65 of the lip
height) are here action parameters, chosen by learned success predictors from a stereo height map of the object:
  push  a_p in [0,1]^6: mode (back push | press on top and drag), x offset, height (back) or press point (press), press depth, hand
        pitch, overhang goal
  pinch a_g in [0,1]^4: x offset, grip height, insertion past the edge, hand pitch
The push runs in measure -> push the missing overhang -> re-measure rounds (no per-object rule); the pinch parameters are chosen from
the height map measured after the push. Collection: isaac/collect_learn.py (random parameters), training: tools/train_learn.py."""
import numpy as np
import skill_c as C
from perception import backproject, sgbm_depth
from skill_c import R_DOWN, R_MID, R_PINCH
from skills_ab import DESCEND_STEP, SLOW_STEP, TIP_BELOW_TCP, TOUCH_N, hold

G, HALF = 32, 0.08                 # height map: G x G cells over +-HALF m around the footprint centre (5 mm cells), world axes
N_P, N_G = 6, 4
PUSH_ROUNDS = 6                    # press-drag slips (smoke: 4 rounds left Box3 / Clock2 short with steady progress)
OVER_TOL = 0.004
PRESS_MAX_N = 40.0                 # N, total vertical force limit of the press-drag (0 = off), isaac/run_e2e.py --press-max
MIN_OVER_PINCH = 0.003             # pinch only if this much is measured past the edge


def rotx(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])


# ------------------------------------------------------------------------------------------------ features
def observe(rig, rng=None):
    """One stereo capture -> features for both depth sources ('sgbm' = stereo, used by the skill; 'depth' = rendered depth, upper
    bound for ablation). Each: maps (3, G, G) float32 = [object occupancy, max height above the table (m), valid height],
    plus scalars and the footprint points (table-plane xy of the object pixels) for the overhang."""
    from e2e import _right_masks, outline_height
    env, s = rig.env, rig.s
    L, Rr, depth_gt, mask = rig.capture()
    if mask.sum() < 50:
        return None
    h_out, n_out = outline_height(rig, mask, _right_masks(rig))
    tz, cam_p = env.cfg.table_z, rig.cams["left"][1]
    dirs = backproject(np.ones((s.height, s.width)), rig.R, cam_p, rig.f_px, s.height, s.width)[mask] - cam_p
    d_s, ok_s, _ = sgbm_depth(L, Rr, rig.f_px, s.baseline, s)
    out = {}
    for src, (dep, ok) in (("sgbm", (d_s, ok_s)), ("depth", (depth_gt, np.isfinite(depth_gt) & (depth_gt > 0)))):
        P = backproject(np.where(ok, dep, 0.0), rig.R, cam_p, rig.f_px, s.height, s.width)
        m_ok = (mask & ok)[mask]
        h = P[mask][:, 2] - tz
        good = m_ok & (h > -0.003) & (h < 0.08)
        h_ref = float(np.median(h[good])) if good.sum() > 20 else (h_out if np.isfinite(h_out) else 0.005)
        t = (tz + max(h_ref, 0.0) - cam_p[2]) / dirs[:, 2]
        fp = (cam_p + t[:, None] * dirs)[:, :2]                       # footprint: rays to the plane at the median height
        ctr = np.median(fp, 0)
        maps = np.zeros((3, G, G), np.float32)
        ij = np.floor((fp - ctr + HALF) / (2 * HALF) * G).astype(int)
        inb = (ij >= 0).all(1) & (ij < G).all(1)
        maps[0][ij[inb, 1], ij[inb, 0]] = 1.0                           # row = y, col = x
        pts = P[mask][good][:, :2]
        ij2 = np.floor((pts - ctr + HALF) / (2 * HALF) * G).astype(int)
        in2 = (ij2 >= 0).all(1) & (ij2 < G).all(1)
        np.maximum.at(maps[1], (ij2[in2, 1], ij2[in2, 0]), h[good][in2].astype(np.float32))
        maps[2][ij2[in2, 1], ij2[in2, 0]] = 1.0
        t_hat = float(np.percentile(h[good], 95)) if good.sum() > 20 else (h_out if np.isfinite(h_out) else 0.005)
        ext = fp.max(0) - fp.min(0)
        over = float(np.percentile(fp[:, 1], 99.5) - env.edge_y)
        out[src] = dict(maps=maps, ctr=ctr, t_hat=t_hat, ext=ext, over=over, fp=fp,
                        scal=np.array([env.edge_y - ctr[1], ctr[0], t_hat, h_out if np.isfinite(h_out) else 0.0, ext[0], ext[1],
                                       float(good.mean()), over], np.float32))
    out["h_out"], out["n_out"], out["rgb"] = h_out, n_out, L
    return out


# ------------------------------------------------------------------------------------------------ parameters
def push_params(a, f):
    a = np.clip(np.asarray(a, float), 0, 1)
    hx, hy = 0.5 * f["ext"]
    return dict(mode="press" if a[0] >= 0.5 else "back", dx=(a[1] - 0.5) * 2 * 0.6 * hx, h_tip=a[2] * f["t_hat"],
                u=(a[2] - 0.5) * 2 * 0.7 * hy, press=0.001 + 0.007 * a[3], pitch=np.deg2rad(-10 + 40 * a[4]), goal=0.010 + 0.030 * a[5])


def pinch_params(a, f):
    a = np.clip(np.asarray(a, float), 0, 1)
    fp = f["fp"]
    o = fp[fp[:, 1] > f["fp"][:, 1].max() - 0.006]                    # the outermost 6 mm of the footprint (the overhanging edge)
    x0, w = float(np.median(o[:, 0])), float(np.ptp(o[:, 0])) if len(o) > 1 else 0.0
    return dict(x=x0 + (a[0] - 0.5) * 2 * 0.5 * w, z=-0.002 + a[1] * (f["t_hat"] + 0.006), ins=-0.005 + 0.025 * a[2],
                pitch=np.deg2rad(-15 + 40 * a[3]))


# ------------------------------------------------------------------------------------------------ primitive
def pose2d(env):
    s = env.object_state()
    return np.array([s.pos[0], s.pos[1], s.yaw])


def ref_over(ctx):
    """Evaluation only: overhang (mm) of the first, unoccluded footprint carried along with the simulated object pose."""
    p, q, fp = ctx.pose0, pose2d(ctx.env), ctx.fp0
    c, s = np.cos(q[2] - p[2]), np.sin(q[2] - p[2])
    y = q[1] + s * (fp[:, 0] - p[0]) + c * (fp[:, 1] - p[1])
    return round(1000 * float(np.percentile(y, 99.5) - ctx.env.edge_y), 1)


class LCtx(C.Ctx):
    def __init__(self, env, rig, rng):
        super().__init__(env)
        self.rig, self.rng = rig, rng
        self.obs, self.R_pinch = None, None
        self.start = env.tcp()[0].copy()
        self.pose0 = pose2d(env)


def _up_to(ctx, z):
    cur = ctx.env.tcp()[0]
    return (yield from C.move(ctx, np.array([cur[0], cur[1], max(cur[2], z)]), C.cur_R(ctx), 1.0, tol=0.01, max_steps=150))


def push(ctx, a, replan=None, clear=False):
    """Rounds of measure -> push the missing overhang. back: tips at h_tip behind the back face, move toward the edge until contact,
    then the missing overhang. press: tips descend on the top at the press point until contact, press deeper, drag.
    replan(k, over, over_prev) (mm) -> a: parameters re-chosen after every re-measurement (learn_policy.ForceAware).
    clear: the hand leaves the object (start pose) before every re-measurement; it hides the overhanging edge otherwise."""
    env, c = ctx.env, ctx.cfg
    tz = c.table_z
    for k in range(PUSH_ROUNDS + 1):
        if k:
            if clear:
                near = observe(ctx.rig, ctx.rng)
                yield from C.move(ctx, ctx.start, C.cur_R(ctx), 1.0, tol=0.01, max_steps=150)
            ctx.obs = observe(ctx.rig, ctx.rng)
            z, tilt = env.object_state().pos[2] - tz, tilt_deg(env)
            ctx.info.setdefault("round_true", []).append([ref_over(ctx), round(1000 * float(z), 1), round(tilt, 1)])
            if clear:
                ctx.info.setdefault("over_near", []).append(round(1000 * near["sgbm"]["over"], 1) if near else None)
                if ctx.obs and near:
                    ctx.obs["rgb_near"] = near["rgb"]
            if ctx.obs is None:
                ctx.info["fail_reason"] = "lost"
                return False
        f = ctx.obs["sgbm"]
        log = ctx.info.setdefault("over_log", [])
        log.append(round(1000 * f["over"], 1))
        if replan and k:
            a = np.asarray(replan(k, log[-1], log[-2], ctx.obs), float)
        ctx.info.setdefault("a_rounds", []).append(a.round(4).tolist())
        p = push_params(a, f)
        if f["over"] >= p["goal"] - OVER_TOL:
            return True
        if k == PUSH_ROUNDS:
            break
        need = p["goal"] - f["over"]
        cx, cy = f["ctr"]
        transit = tz + max(c.transit_dz, f["t_hat"] + 0.03)
        R = rotx(-p["pitch"]) @ R_DOWN                           # as closed_loop.py push_tilt_deg: > 0 hand ahead of the tips
        ok = yield from _up_to(ctx, transit)
        if p["mode"] == "back":
            yb = float(f["fp"][:, 1].min())
            z = tz + TIP_BELOW_TCP + p["h_tip"]
            ok = ok and (yield from C.move(ctx, np.array([cx + p["dx"], yb - 0.02, transit]), R, 1.0, tol=0.006, max_steps=300, trim=True))
            ok = ok and (yield from C.move_safe(ctx, np.array([cx + p["dx"], yb - 0.02, z]), R, 1.0, tol=0.006))
            if not ok:
                ctx.info["fail_reason"] = "push_unreachable"
                return False
            # commanded distance from the measured back face (a force touch test missed light objects: 5-30 g slide away at < 3 N)
            y, y_end = env.tcp()[0][1], yb + need + 0.006
            while y < y_end:
                y = min(y + c.push_step, y_end)
                env.step(np.array([cx + p["dx"], y, z]), R, 1.0, speed=c.push_speed)
                ctx.info["push_steps"] = ctx.info.get("push_steps", 0) + 1
                yield
            for _ in range(5):
                env.step(np.array([cx + p["dx"], y_end, z]), R, 1.0, speed=c.push_speed)
                yield
            yield from C.move(ctx, np.array([cx + p["dx"], y - 0.01, z]), R, 1.0, speed=0.5, tol=0.01, max_steps=40)
        else:
            px, py = cx + p["dx"], cy + p["u"]
            ok = ok and (yield from C.move(ctx, np.array([px, py, transit]), R, 1.0, tol=0.006, max_steps=150, trim=True))
            # the descent goes down to the contact anyway: a hand hanging a little low over the press point is not a failure
            ok = ok or float(np.linalg.norm(env.tcp()[0][:2] - [px, py])) < 0.010
            if not ok:
                ctx.info["fail_reason"] = "push_unreachable"
                return False
            env.tare()
            z, touched = env.tcp()[0][2], False
            for _ in range(160):
                if env.touching(TOUCH_N):
                    touched = True
                    break
                z = max(z - (SLOW_STEP if z - TIP_BELOW_TCP - tz < 0.012 else DESCEND_STEP), tz + TIP_BELOW_TCP - 0.004)
                env.step(np.array([px, py, z]), R, 1.0, speed=0.3)
                yield
            if not touched:
                ctx.info["fail_reason"] = "push_no_touch"
                return False
            zp, dz = env.tcp()[0][2] - p["press"], 0.0
            y, y_end = env.tcp()[0][1], py + need + 0.004

            def relief(dz):
                """Force control: lift while the total vertical force is too high, come back down after"""
                if not PRESS_MAX_N:
                    return 0.0
                over = env.f_ext - PRESS_MAX_N
                return min(dz + 0.001 + 5e-5 * over, 0.02) if over > 0 else max(dz - 0.0005, 0.0)
            if PRESS_MAX_N:                              # press gradually: the full depth at once gave 75-110 N before the drag
                dz = p["press"]
                while dz > 0 and env.f_ext < 0.6 * PRESS_MAX_N:
                    dz = max(dz - 0.0005, 0.0)
                    env.step(np.array([px, y, zp + dz]), R, 1.0, speed=0.3)
                    yield
            for _ in range(5):
                dz = relief(dz)
                env.step(np.array([px, y, zp + dz]), R, 1.0, speed=0.3)
                yield
            while y < y_end:
                y, dz = min(y + 0.002, y_end), relief(dz)
                ctx.info["press_relief"] = max(ctx.info.get("press_relief", 0.0), dz)
                env.step(np.array([px, y, zp + dz]), R, 1.0, speed=c.push_speed)
                ctx.info["push_steps"] = ctx.info.get("push_steps", 0) + 1
                yield
        yield from _up_to(ctx, transit)
    if f["over"] >= MIN_OVER_PINCH:             # rounds used up short of the goal: pinch what is past the edge (data v1)
        ctx.info["push_capped"] = True
        return True
    ctx.info["fail_reason"] = "push_short"
    return False


def pinch(ctx, a):
    env, c = ctx.env, ctx.cfg
    tz, f = c.table_z, ctx.obs["sgbm"]
    p = pinch_params(a, f)
    ctx.info["pinch"] = {k: round(float(v), 4) for k, v in p.items()}
    xs, zc = p["x"], tz + p["z"]
    ctx.R_pinch = Rp = env.yawed(rotx(p["pitch"]) @ R_PINCH, [xs, env.edge_y + 0.01])
    transit, top = tz + c.transit_dz + f["t_hat"], tz + c.rot_dz
    out, rot = np.array([xs, env.edge_y + 0.10, transit]), np.array([xs, env.edge_y + 0.10, top])
    ok = yield from _up_to(ctx, transit)
    ok = ok and (yield from C.move(ctx, out, R_DOWN, -1.0, tol=0.01, max_steps=300, trim=True))
    ok = ok and (yield from C.move(ctx, rot, R_DOWN, -1.0, tol=0.01, max_steps=300, trim=True))
    ok = ok and (yield from C.move(ctx, rot, env.yawed(R_MID, rot[:2]), -1.0, tol=0.01, max_steps=300, trim=True))
    ok = ok and (yield from C.move(ctx, rot, Rp, -1.0, tol=0.01, max_steps=300, trim=True))
    ok = ok and (yield from C.move(ctx, np.array([xs, env.edge_y + 0.07, zc]), Rp, -1.0, tol=0.004, max_steps=300, trim=True))
    if not ok:
        ctx.info["fail_reason"] = "align_unreachable"
        return False
    yield from C.move(ctx, np.array([xs, env.edge_y + c.pad_tcp_offset - p["ins"], zc]), Rp, -1.0, speed=0.5, tol=0.006,
                      max_steps=120)
    pos = env.tcp()[0].copy()
    for _ in range(c.close_steps):
        env.step(pos, Rp, 1.0)
        yield
    ctx.info["grip_width"] = w = env.gripper_width()
    if w < 0.001:
        ctx.info["fail_reason"] = "miss"
        return False
    out = pos + np.array([0, 0.02, 0])
    yield from C.move(ctx, out, Rp, 1.0, speed=0.3, tol=0.006, max_steps=60)
    ok = yield from C.move(ctx, out + np.array([0, 0, c.lift_height_eef + 0.05]), Rp, 1.0, speed=0.4, tol=0.01, max_steps=200)
    if not (ok or env.lifted()):
        ctx.info["fail_reason"] = "lift"
        return False
    ctx.R_grasp = Rp
    return (yield from hold(ctx))


def tilt_deg(env):
    """True tilt, logged only (cloth taken for a rigid object: no rigid pose)"""
    return env.object_tilt()


def run_episode(env, rig, seed, a_push_fn, a_pinch_fn, max_steps=2400, on_step=None, record=None, replan=None, clear=False):
    """One episode (scene already reset). a_push_fn(obs0) -> a_p, a_pinch_fn(obs1) -> a_g (policy or random). record: dict that gets
    the observations and parameters for the dataset. Returns the result row."""
    ctx = LCtx(env, rig, np.random.default_rng(seed + 3))
    row = dict(seed=seed, **env.obj_info)
    ctx.obs = obs0 = observe(rig, ctx.rng)
    if obs0 is None:
        return dict(row, success=False, believed=False, result="fail:perception", stage="obs0")
    ctx.fp0 = obs0["sgbm"]["fp"]
    a_p = np.asarray(a_push_fn(obs0), float)
    row["a_push"] = a_p.round(4).tolist()
    if record is not None:
        record.update(obs0=obs0, a_push=a_p)

    def drive(gen, phase):
        try:
            while True:
                next(gen)
                if on_step:
                    on_step(env)
                if env.safety_reason:
                    return f"safety:{env.safety_reason}"
                if env.steps >= max_steps:
                    return "fail:max_steps"
        except StopIteration as e:
            return None if e.value else f"fail:{ctx.info.pop('fail_reason', phase)}"

    res = drive(push(ctx, a_p, replan, clear), "push")
    t = env.object_state()
    row.update(over_true=float(t.pos[1] - env.edge_y), tilt_push=tilt_deg(env), z_push=float(t.pos[2] - env.cfg.table_z),
               over_log=ctx.info.get("over_log"), push_steps=ctx.info.get("push_steps", 0),
               push_capped=bool(ctx.info.get("push_capped")), data_v=1,
               a_rounds=ctx.info.get("a_rounds"), round_true=ctx.info.get("round_true"), over_near=ctx.info.get("over_near"),
               f_push_peak=env.f_table_peak, press_relief=ctx.info.get("press_relief"))
    on_table = row["z_push"] > -0.02 and row["tilt_push"] < 30
    row["push_ok"] = bool(res is None and on_table)
    obs1 = ctx.obs if res is None else None
    if res is None and obs1["sgbm"]["over"] < MIN_OVER_PINCH:
        res = "fail:push_short"
    if res is None:
        a_g = np.asarray(a_pinch_fn(obs1), float)
        row["a_pinch"] = a_g.round(4).tolist()
        if record is not None:
            record.update(obs1=obs1, a_pinch=a_g)
        res = drive(pinch(ctx, a_g), "pinch")
        row["pinch"] = ctx.info.get("pinch")
        row["grip_width"] = ctx.info.get("grip_width")
        row["stage"] = "pinch"
    else:
        row["stage"] = "push"
    if res and res.startswith("safety"):
        env.cfg.safety = False
        try:
            for _ in C.retreat(ctx):
                pass
        finally:
            env.cfg.safety = True
    ok = bool(env.success())
    row.update(success=ok, believed=res is None, result="success" if ok else (res or "fail:hold"), steps=env.steps, f_table_peak=env.f_table_peak,
               f_other_peak=env.f_other_peak)
    return row

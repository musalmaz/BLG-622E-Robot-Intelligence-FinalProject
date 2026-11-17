"""Kaydirma, egme, parmak sokma, kapatma ve kaldirma primitifleri.

Her primitif bir jenerator: her adimda bir eylem `yield` eder, bitince True/False doner.
`ctx.obs` her env adimindan sonra calistirici tarafindan guncellenir.
"""
from __future__ import annotations

import numpy as np

from .arm import R_DOWN, R_MID, R_PINCH


def move(ctx, pos, R, grip, speed=1.0, tol=None, max_steps=200):
    """Hedefe git. pos sabit vektor ya da cagrilabilir (her adimda yeniden hesaplanir)."""
    for _ in range(max_steps):
        p = pos() if callable(pos) else pos
        a, ep, er = ctx.arm.action(ctx.obs, p, R, grip, speed)
        if ctx.arm.reached(ep, er, tol):
            return True
        yield a
    return False


def hold(ctx, steps, grip):
    pos = ctx.obs["robot0_eef_pos"].copy()
    R = None
    from robosuite.utils import transform_utils as T
    R = T.quat2mat(ctx.obs["robot0_eef_quat"])
    for _ in range(steps):
        a, *_ = ctx.arm.action(ctx.obs, pos, R, grip)
        yield a
    return True


def _rise_to(ctx, z, R, grip):
    p = ctx.obs["robot0_eef_pos"]
    ok = yield from move(ctx, np.array([p[0], p[1], z]), _cur_R(ctx) if R is None else R, grip, tol=0.01)
    return ok


def _cur_R(ctx):
    from robosuite.utils import transform_utils as T
    return T.quat2mat(ctx.obs["robot0_eef_quat"])


def move_safe(ctx, pos, R, grip, speed=1.0, tol=None):
    """Once guvenli yuksege cik, yanal git, sonra alcal (masayi/nesneyi surtmeden)."""
    c = ctx.cfg.control
    cur = ctx.obs["robot0_eef_pos"]
    top = ctx.env.table_z + c.transit_dz
    ok = yield from move(ctx, np.array([cur[0], cur[1], top]), _cur_R(ctx), grip, speed, tol=0.01)
    if not ok:
        return False
    ok = yield from move(ctx, np.array([pos[0], pos[1], top]), R, grip, speed, tol=0.01)
    if not ok:
        return False
    return (yield from move(ctx, np.asarray(pos), R, grip, min(speed, 0.4), tol))


def _back_radius(s) -> float:
    return float(s.size[0] if s.shape == "disk" else np.hypot(*s.size))


def overhang_goal(c, s) -> float:
    """Itme hedefi (tasma, m). fixed: sabit; adaptive: nesne boyutuna gore, agirlik merkezi
    kenarin icinde kalacak sekilde (tasma < merkezden uca mesafe - overhang_max_com)."""
    if c.overhang_mode == "fixed":
        return c.overhang_target
    half = s.back_extent()                       # merkezden +y ucuna mesafe
    cap = half - c.overhang_max_com              # bundan fazlasinda agirlik merkezi kenari asar
    if c.overhang_mode == "feedback":            # parametresiz: kavramaya yetecek tasma, agirlik merkezi payi SERT kisit
        return float(min(c.overhang_grip, cap))
    return float(min(max(c.overhang_min, c.overhang_frac * half), cap))


# ---------------------------------------------------------------- kaydirma
def slide(ctx):
    """Nesneyi +y'de masa kenarina dogru it, hedef tasma saglanana dek."""
    c = ctx.cfg.control
    if ctx.cfg.ablation.perception != "oracle":       # reset sonrasi nesne yerlessin, sonra algila
        pos0 = ctx.obs["robot0_eef_pos"].copy()
        R0 = _cur_R(ctx)
        for _ in range(15):
            a, *_ = ctx.arm.action(ctx.obs, pos0, R0, 1.0)
            yield a
    verify = ctx.cfg.ablation.perception != "oracle"
    for attempt in range(1 + (c.push_retries if verify else 0)):
        s = ctx.state(refresh=True)
        pt = ctx.cfg.perturb
        x0 = s.pos[0] + pt.push_dx
        z = s.table_z + c.push_height + pt.push_dz
        push_step, push_speed = c.push_step * pt.push_speed_scale, min(c.push_speed * pt.push_speed_scale, 1.0)
        start = np.array([x0, s.pos[1] - s.back_extent() - 0.020, z])
        ok = yield from move_safe(ctx, start, R_DOWN, 1.0, tol=0.006)
        if not ok:
            return False
        y_cmd = ctx.obs["robot0_eef_pos"][1]
        ctx.info["push_steps"] = ctx.info.get("push_steps", 0)
        goal = overhang_goal(c, s)
        ctx.info["overhang_goal"] = goal
        reached = False
        xs, depth0 = s.best_pinch()
        # algi modu: it-bak. Itici nesneyi kapattigi icin itme sirasinda olcum yok; temiz goruntuden kalan tasma
        # (hedef - mevcut) olculur, iticinin duracagi konum "nesne merkezi + push_gain*kalan - takip ofseti" ile
        # hesaplanir (ofset oracle ile olculdu: kalin nesnede ~3,6 cm, ince nesnede itici ustten surtunerek ~0,7 cm),
        # sonra geri cekilip yeniden olculur.
        if verify:
            follow = (c.push_follow_offset_thin if s.thickness < c.thin_threshold
                      else s.back_extent() + ctx.cfg.perception.push_contact_gap)
            y_eef0 = ctx.obs["robot0_eef_pos"][1]
            y_stop = max(s.pos[1] + c.push_gain * max(goal - depth0, 0.0) - follow, y_eef0 + c.push_min_travel) + pt.push_extra
        for i in range(300):
            if verify:
                if ctx.obs["robot0_eef_pos"][1] >= y_stop:        # olculen itici konumu (komut, temasta geride kalir)
                    reached = True
                    break
            else:
                s = ctx.state()
                xs, depth = s.best_pinch()
                ctx.info.update(overhang=depth, pinch_x=xs)
                if depth >= goal + pt.push_extra:
                    reached = True
                    break
                if s.pos[1] > s.edge_y - c.overhang_max_com:   # agirlik merkezi kenara cok yakin
                    ctx.info["fail_reason"] = "com_past_edge"
                    return False
                if ctx.obs["robot0_eef_pos"][1] > s.pos[1] + 0.02:          # itici nesnenin ustunden gecti
                    ctx.info["fail_reason"] = "pusher_passed_object"
                    return False
            y_cmd += push_step
            target = np.array([x0, y_cmd, z])
            a, *_ = ctx.arm.action(ctx.obs, target, R_DOWN, 1.0, speed=push_speed)
            ctx.info["push_steps"] += 1
            yield a
        if not reached:
            ctx.info["fail_reason"] = "push_timeout"
            return False
        if not verify:
            return True
        ctx.info["push_y_stop"] = float(y_stop)
        if c.open_loop:                                        # no look-back: the object is assumed to sit in front of the pusher
            from dataclasses import replace
            y_obj = float(ctx.obs["robot0_eef_pos"][1] + follow)
            ctx._state = replace(s, pos=np.array([s.pos[0], y_obj, s.pos[2]]))
            ctx.info["open_loop_pred_y"] = y_obj
            return True
        # algi modu: itici nesneyi kapatirken kestirim yaniltabilir; iticiyi yukari-geri cekip temiz goruntuyle dogrula
        cur = ctx.obs["robot0_eef_pos"]
        away = np.array([cur[0], cur[1] - 0.04, s.table_z + c.transit_dz])
        yield from move(ctx, away, R_DOWN, 1.0, tol=0.01, max_steps=80)
        for _ in range(3):                                     # temiz (kapanmasiz) bir olcum gelene dek
            s = ctx.state(refresh=True)
            if ctx.fresh:
                break
            yield from move(ctx, away + np.array([0, -0.04, 0.05]), R_DOWN, 1.0, tol=0.02, max_steps=40)
        xs, depth = s.best_pinch()
        ctx.info.update(overhang=depth, pinch_x=xs, verify_depth=depth, push_attempts=attempt + 1)
        if ctx.fresh and depth >= c.verify_frac * goal:
            return True
        if s.pos[1] > s.edge_y - c.overhang_max_com:
            ctx.info["fail_reason"] = "com_past_edge"
            return False
    ctx.info["fail_reason"] = "push_verify_failed"
    return False


# ---------------------------------------------------- hizalan / parmak sokma
def align(ctx):
    """Itici geri cekilir; kenar disinda once don (R_DOWN -> R_MID -> R_PINCH), sonra kavrama noktasina in."""
    c = ctx.cfg.control
    s = ctx.state()
    xs, depth = s.best_pinch()
    xs += ctx.cfg.perturb.pinch_dx
    zc = s.table_z + s.thickness / 2 + ctx.cfg.perturb.pinch_dz
    ctx.info["pinch_x"] = xs
    transit = s.table_z + c.transit_dz
    top = s.table_z + c.rot_dz
    cur = ctx.obs["robot0_eef_pos"]
    out = np.array([xs, s.edge_y + 0.10, transit])
    rot_pos = np.array([xs, s.edge_y + 0.10, top])
    Rmid = ctx.arm.yawed(R_MID, rot_pos[:2])
    Rpinch = ctx.arm.yawed(R_PINCH, [xs, s.edge_y + 0.01])
    ctx.R_pinch = Rpinch
    ok = yield from move(ctx, np.array([cur[0], cur[1], transit]), _cur_R(ctx), 1.0, tol=0.01)
    ok = ok and (yield from move(ctx, out, R_DOWN, -1.0, tol=0.01, max_steps=300))      # nesnenin ustunden disari
    ok = ok and (yield from move(ctx, rot_pos, R_DOWN, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from move(ctx, rot_pos, Rmid, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from move(ctx, rot_pos, Rpinch, -1.0, tol=0.01, max_steps=300))
    ok = ok and (yield from move(ctx, np.array([xs, s.edge_y + 0.07, zc]), Rpinch, -1.0, tol=0.004, max_steps=300))
    if not ok:
        ctx.info["fail_reason"] = "align_unreachable"
    return ok


def insert(ctx):
    """Acik parmaklari nesnenin tasan seridine -y yonunde sok."""
    c = ctx.cfg.control
    s = ctx.state()
    xs, depth = s.best_pinch()
    xs += ctx.cfg.perturb.pinch_dx
    zc = s.table_z + s.thickness / 2 + ctx.cfg.perturb.pinch_dz
    target = np.array([xs, s.edge_y + c.pad_tcp_offset + ctx.cfg.perturb.pinch_dy, zc])
    ok = yield from move(ctx, target, ctx.R_pinch, -1.0, speed=0.5, tol=0.006, max_steps=120)
    ctx.info["insert_ok"] = ok
    return ok


def close(ctx):
    c = ctx.cfg.control
    s0 = ctx.state()
    pos = ctx.obs["robot0_eef_pos"].copy()
    for _ in range(c.close_steps):
        a, *_ = ctx.arm.action(ctx.obs, pos, ctx.R_pinch, ctx.cfg.perturb.grip_cmd)
        yield a
    if not ctx.cfg.ablation.use_gripper_width or ctx.cfg.control.open_loop:       # ablation / open-loop baseline: no grasp check
        return True
    w = float(ctx.obs["gripper_width"])
    ctx.info["grip_width"] = w
    # nesne arada ise aciklik ~kalinlik; bos kapanmissa ~0
    return w > 0.5 * s0.thickness


def lift(ctx):
    """Tutulu nesneyle once kenardan 2 cm disari, sonra yukari (alt parmak masa kenarina surtmesin)."""
    c = ctx.cfg.control
    cur = ctx.obs["robot0_eef_pos"].copy()
    out = cur + np.array([0, 0.02, 0])
    g = ctx.cfg.perturb.grip_cmd
    ls = ctx.cfg.perturb.lift_speed
    ok = yield from move(ctx, out, ctx.R_pinch, g, speed=min(0.3 * ls, 1.0), tol=0.006, max_steps=60)
    top = out + np.array([0, 0, c.lift_height])
    return (yield from move(ctx, top, ctx.R_pinch, g, speed=min(0.5 * ls, 1.0), tol=0.01, max_steps=120))


def hold_grasp(ctx):
    c = ctx.cfg.control
    pos = ctx.obs["robot0_eef_pos"].copy()
    for _ in range(c.hold_steps):
        if ctx.env._check_success():
            return True
        a, *_ = ctx.arm.action(ctx.obs, pos, ctx.R_pinch, ctx.cfg.perturb.grip_cmd)
        yield a
    return bool(ctx.env._check_success())


def retreat(ctx):
    """Guvenlik: gripper'i ac ve yukari cekil."""
    cur = ctx.obs["robot0_eef_pos"]
    target = np.array([cur[0], cur[1], cur[2] + 0.10])
    yield from move(ctx, target, _cur_R(ctx), -1.0, speed=0.5, tol=0.01, max_steps=40)
    return True

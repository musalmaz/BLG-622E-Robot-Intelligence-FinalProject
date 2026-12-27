"""Kinematic check of skill B's approach (isaac/skill_pen.py) without the simulator: Panda forward kinematics + the same damped
least-squares controller as ThinEdgeEnv.step (joint limits, no dynamics, no contact), run from home_q through the approach moves.
  python isaac/pen_reach.py [rows.jsonl ...]    predicted reach against the recorded results"""
import numpy as np

HOME = np.array([0.037, -0.316, 0.067, -1.36, 0.024, 1.074, 0.899])
LO = np.array([-2.8973, -1.7628, -2.8973, -3.0718, -2.8973, -0.0175, -2.8973])
HI = np.array([2.8973, 1.7628, 2.8973, -0.0698, 2.8973, 3.7525, 2.8973])
BASE, BASE_YAW = np.array([0.0, 0.72, 0.52]), -np.pi / 2
TCP, DT = 0.1034, 1 / 20
KP, VMAX, KR, WMAX, DAMP, ROT_TOL = 10.0, 0.5, 4.0, 1.5, 0.05, 0.04
# modified DH: a(i-1), alpha(i-1), d(i)
DH = [(0, 0, .333), (0, -np.pi / 2, 0), (0, np.pi / 2, .316), (.0825, np.pi / 2, 0), (-.0825, -np.pi / 2, .384), (0, np.pi / 2, 0), (.088, np.pi / 2, 0)]


def _rz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])


def fk(q, base=None):
    """-> TCP position, hand rotation, 6x7 Jacobian at the TCP (world)."""
    R, p = (_rz(BASE_YAW), BASE.copy()) if base is None else (_rz(base[1]), np.array(base[0], float))
    Z, O = [], []
    for (a, al, d), t in zip(DH, q):
        ca, sa = np.cos(al), np.sin(al)
        A = np.array([[1, 0, 0], [0, ca, -sa], [0, sa, ca]])
        p = p + R @ (np.array([a, 0, 0]) + A @ np.array([0, 0, d]))
        R = R @ A @ _rz(t)
        Z.append(R[:, 2]), O.append(p)
    R = R @ _rz(-np.pi / 4)
    p = p + R[:, 2] * (0.107 + TCP)
    J = np.array([np.r_[np.cross(z, p - o), z] for z, o in zip(Z, O)]).T
    return p, R, J


def rot_err(Rg, Rc):
    E = Rg @ Rc.T
    ang = np.arccos(np.clip((np.trace(E) - 1) / 2, -1, 1))
    if ang < 1e-6:
        return np.zeros(3)
    v = np.array([E[2, 1] - E[1, 2], E[0, 2] - E[2, 0], E[1, 0] - E[0, 1]])
    if np.pi - ang < 1e-3:
        A = (E + np.eye(3)) / 2
        x = A[:, int(np.argmax(np.diag(A)))]
        return ang * x / np.linalg.norm(x)
    return ang * v / (2 * np.sin(ang))


def move(q, pos, R, speed=1.0, tol=0.003, n=200):
    """The controller's motion to (pos, R) -> (reached, q, remaining position error m, rotation error rad)"""
    for _ in range(n):
        p, Rc, J = fk(q)
        ep, er = pos - p, rot_err(R, Rc)
        if np.linalg.norm(ep) < tol and np.linalg.norm(er) < ROT_TOL:
            return True, q, np.linalg.norm(ep), np.linalg.norm(er)
        v, w = KP * ep, KR * er
        v *= min(1, speed * VMAX / max(np.linalg.norm(v), 1e-9))
        w *= min(1, WMAX / max(np.linalg.norm(w), 1e-9))
        dq = J.T @ np.linalg.solve(J @ J.T + DAMP ** 2 * np.eye(6), np.r_[v, w])
        q = np.clip(q + dq * DT, LO, HI)
    return False, q, np.linalg.norm(ep), np.linalg.norm(er)


def approach(pre, grip, R, q=HOME, far=0.0):
    """approach_axis + descend_axis, targets shifted `far` (m) away from the base -> dict(ok, stage, ep_mm, er_deg, margin: distance to the nearest joint limit in rad)"""
    d = np.array([*(pre[:2] - BASE[:2]), 0.0])
    pre, grip = (x + far * d / np.linalg.norm(d) for x in (pre, grip))
    p, Rc, _ = fk(q)
    high = pre[2]
    for name, x, Rg, tol, n, sp in (("rise", np.array([p[0], p[1], max(p[2], high)]), Rc, .01, 150, 1), ("above", np.array([pre[0], pre[1], high]), Rc, .01, 300, 1),
                                    ("turn", np.array([pre[0], pre[1], high]), R, .01, 300, 1), ("pre", pre, R, .006, 200, 1), ("descend", grip, R, .004, 200, .3)):
        ok, q, ep, er = move(q, x, Rg, sp, tol, n)
        if not ok:
            break
    return dict(ok=ok, stage=name, ep_mm=round(1000 * ep, 1), er_deg=round(np.degrees(er), 1), margin=round(float(np.min(np.r_[q - LO, HI - q])), 2),
                joint=int(np.argmin(np.minimum(q - LO, HI - q))) + 1)


R_DOWN = np.stack([[0, -1, 0], [-1, 0, 0], [0, 0, -1]], axis=1).astype(float)
TIP, RIM, DMAX, DMIN = 0.009, 0.012, 0.05, 0.004


def pose(r, pitch_max=30.0, flip=None):
    """Pre-grasp, grip point and hand orientation as skill_pen._frame / approach_axis, from the recorded true pen pose of a row."""
    t, az = np.radians(r["tilt_deg"]), r["yaw"]
    u = np.array([np.cos(az), np.sin(az), 0])
    a = np.sin(t) * u + np.array([0, 0, np.cos(t)])
    rim = np.array([r["x"], r["y"], 0.8 + r["holder_height"]]) + u * (r["holder_radius"] - r["pen_radius"] / np.cos(t))
    top = rim + a * r["h_e"] / a[2]
    c = np.cross(a, [0, 0, 1.0])
    c /= np.linalg.norm(c)
    ph = min(t, np.radians(pitch_max))
    z = -(np.cos(ph) * np.array([0, 0, 1.0]) + np.sin(ph) * u)
    Rs = [np.stack([np.cross(k, z), k, z], 1) for k in (c, -c)]
    Rs.sort(key=lambda R: np.arccos(np.clip((np.trace(R_DOWN.T @ R) - 1) / 2, -1, 1)))
    R = Rs[1 if flip else 0]
    depth = np.clip((r["h_e"] - TIP * -R[2, 2] - RIM) / max(a[2], .3), DMIN, DMAX)
    return top + a * (TIP + .01), top - a * depth, R


if __name__ == "__main__":
    import json
    import sys
    fs = sys.argv[1:] or ["results/isaac/e2e_v3/pen_learned.jsonl", "results/isaac/skills/axial_extract_nominal.jsonl"]
    tab = {}
    for f in fs:
        for r in map(json.loads, open(f)):
            base = approach(*pose(r))
            real = r["result"] if r["result"] in ("success", "fail:approach_unreachable") else "other fail"
            tab[real, base["ok"]] = tab.get((real, base["ok"]), 0) + 1
            if not r["success"] or not base["ok"]:
                alt = {(pm, fl): approach(*pose(r, pm, fl)) for pm in (30, 15, 0) for fl in (0, 1)}
                away = np.degrees(np.arctan2(np.sin(r["yaw"] + np.pi / 2), np.cos(r["yaw"] + np.pi / 2)))
                print(f"{r['asset'][11:30]:20s} {r['seed']} {r['result'][5:] if not r['success'] else 'OK':28s} tilt {r['tilt_deg']:.0f} lean from away-dir {away:+.0f} deg | "
                      f"model {base} | reachable (pitch, flip): {[k for k, v in alt.items() if v['ok']]}")
    print("(real result, model reaches):", tab)

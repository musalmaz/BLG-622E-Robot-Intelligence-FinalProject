"""Cloth (a flat textile sheet, e.g. a dish cloth) on the table: an explicit MuJoCo 3 flex grid in the arena worldbody.

Enabled by env.thin.cloth=true; use SCENE (overrides) for the robot mount the skill needs. The thin rigid object of the scene is still
built (many parts of the code expect one) but is parked off the reachable area at every reset. Modelling choices:
- table support: MuJoCo keeps at most 50 contacts (mjMAXCONPAIR) between a body and a flex. A 225-vertex sheet lying on the table was
  held at 50 changing points: it sank up to 5 mm, jumped 2 cm after the reset and never came to rest (50 mm/s rms), whatever the
  contact stiffness. So every vertex body carries a small sphere that collides with the table only, and the flex itself collides with
  the robot only. The sheet is then flat and at rest, and a step is about 6 times faster;
- inextensible: edge equality constraints; bending stiffness E t^3 / 12 ~ 1e-5 N m (order of a cotton cloth);
- friction 0.3: the table is 0.3 and the finger pads 2.0 (MuJoCo takes the larger of the two), so the pads drag the cloth and the
  cloth slides on the table, as a real cloth on a wooden top;
- the finger contact has a negative solref (direct stiffness / damping): a mass-scaled one lets the fingers pass the 0.1 g vertices;
- cloth contacts have impedance 0.99: with 0.95 the 0.1 g vertices could not carry the finger force and the fingertip went down to
  0.1 mm above the table through a 3 mm cloth; now it stops at ~1 mm (one layer) / ~3.6 mm (two layers). 0.999 is unstable on two layers;
- 1 g of added inertia per vertex (no weight) and contact damping 450: without them a pinched two-layer cloth sometimes blew up and threw
  the hand away. The cloth moves more sluggishly than a real one in fast motions; the pinch is slow;
- CG solver with 300 iterations and tolerance 1e-10 for the whole scene (50 iterations: the cloth slips out of a closed gripper).
"""
from __future__ import annotations

import xml.etree.ElementTree as ET

import mujoco
import numpy as np
from scipy import ndimage

NAME = "cloth"
# robot mount of the cloth scenes: base at table height (the low base of the side grasps cannot lift a hand-down grasp above ~8 cm)
SCENE = ["env.thin.cloth=true", "env.thin.robot_base_z=0.8", "env.thin.home_q=[0.0,-0.75,0.0,-2.75,0.0,2.0,0.785]"]
BIT_SUPPORT, BIT_ROBOT = 2, 4            # collision bits: vertex spheres - table, flex - robot


def cloth_elements(c, table_z: float):
    """(vertex bodies, flex, equality) of the cloth grid."""
    n, r = int(c.cloth_count), float(c.cloth_radius)
    sp = float(c.cloth_size) / (n - 1)
    cx, cy = (float(v) for v in c.cloth_center)
    mv = float(c.cloth_mass) / n ** 2
    inertia = mv * 1e-6                  # never used (the vertices only translate), must be positive
    simp = " ".join(str(float(v)) for v in c.cloth_solimp)
    bodies, names = [], []
    for i in range(n):
        for j in range(n):
            nm = f"{NAME}_{i * n + j}"
            names.append(nm)
            x, y = cx + (i - (n - 1) / 2) * sp, cy + (j - (n - 1) / 2) * sp
            joints = "".join(f'<joint name="{nm}_{k}" type="slide" axis="{ax}" armature="{float(c.cloth_armature)}"/>' for k, ax in zip("xyz", ("1 0 0", "0 1 0", "0 0 1")))
            bodies.append(ET.fromstring(
                f'<body name="{nm}" pos="{x} {y} {table_z + r}"><inertial pos="0 0 0" mass="{mv}" diaginertia="{inertia} {inertia} {inertia}"/>'
                f'{joints}<geom name="{nm}_support" type="sphere" size="{r}" contype="{BIT_SUPPORT}" conaffinity="0" condim="3" priority="1" '
                f'friction="{c.cloth_friction}" solref="0.004 1" solimp="{simp}" group="3" rgba="0 0 0 0"/></body>'))
    el = []
    for i in range(n - 1):
        for j in range(n - 1):
            a, b = i * n + j, (i + 1) * n + j
            el += [a, b, b + 1, a, b + 1, a + 1]
    flex = ET.fromstring(
        f'<flex name="{NAME}" dim="2" radius="{r}" rgba="{" ".join(str(v) for v in c.cloth_rgba)}" body="{" ".join(names)}" '
        f'element="{" ".join(map(str, el))}"><contact contype="{BIT_ROBOT}" conaffinity="{BIT_ROBOT}" condim="3" selfcollide="{"sap" if c.cloth_fold else "none"}" '
        f'solref="{c.cloth_solref[0]} {c.cloth_solref[1]}" solimp="{simp}" friction="{c.cloth_friction}"/><edge damping="0.001"/>'
        f'<elasticity young="{float(c.cloth_young)}" poisson="0" thickness="{float(c.cloth_bend_thickness)}" damping="0.01" elastic2d="bend"/></flex>')
    return bodies, flex, ET.fromstring(f'<flex flex="{NAME}"/>')


def add_cloth(model, c, table_z: float) -> None:
    """Add the cloth to a robosuite ManipulationTask, open the collision bits it uses and set the solver it needs."""
    bodies, flex, eq = cloth_elements(c, table_z)
    for g in model.worldbody.iter("geom"):
        name = g.get("name") or ""
        if name == "table_collision":
            g.set("conaffinity", str(int(g.get("conaffinity", "1")) | BIT_SUPPORT))
        elif name.startswith(("robot0_", "gripper0_")) and (int(g.get("contype", "1")) or int(g.get("conaffinity", "1"))):
            g.set("conaffinity", str(int(g.get("conaffinity", "1")) | BIT_ROBOT))     # the finger meshes have contype 0, conaffinity 1
            if float(c.cloth_pad_friction) > 0 and "finger" in name:
                g.set("friction", f"{float(c.cloth_pad_friction)} 0.005 0.0001")
        elif c.cloth_hidden and name.startswith("thin_") and int(g.get("conaffinity", "1")):
            g.set("conaffinity", str(int(g.get("conaffinity", "1")) | BIT_SUPPORT))   # carries the cloth
    for b in bodies:
        model.worldbody.append(b)
    deformable = model.root.find("deformable")
    if deformable is None:
        deformable = ET.SubElement(model.root, "deformable")
    deformable.append(flex)
    model.equality.append(eq)
    opt = model.root.find("option")
    opt.set("solver", "CG")
    opt.set("iterations", str(int(c.cloth_solver_iterations)))
    opt.set("tolerance", "1e-10")
    opt.set("integrator", "implicitfast")


def randomize(env, rng) -> dict:
    """Difficulty of the next episode (call before env.reset): thickness, finger friction, fold, a small rigid box under the cloth, and a
    constant horizontal error of the perceived cloth (calibration). Returns the drawn values."""
    c = env.thin
    c.cloth_radius = float(rng.uniform(0.00075, 0.002))
    c.cloth_pad_friction = float(np.exp(rng.uniform(np.log(0.35), np.log(1.5))))
    c.cloth_fold = bool(rng.random() < 0.4)
    c.cloth_hidden = bool(not c.cloth_fold and rng.random() < 0.35)
    if c.cloth_hidden:
        c.thickness_mm, c.size_scale_range = float(rng.uniform(8, 18)), [0.45, 0.65]
    env.cloth_bias = rng.normal(0, 0.015, 2)
    return dict(radius=c.cloth_radius, pad_friction=c.cloth_pad_friction, fold=c.cloth_fold, hidden=c.cloth_hidden,
                bias=env.cloth_bias.tolist())


def _ids(env):
    m = env.sim.model._model
    f = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_FLEX, NAME)
    a, n = m.flex_vertadr[f], m.flex_vertnum[f]
    bodies = m.flex_vertbodyid[a:a + n]
    qadr = np.array([m.jnt_qposadr[m.body_jntadr[b]] for b in bodies])     # 3 slide joints (x, y, z) per vertex body
    return m, bodies, qadr


def vertices(env) -> np.ndarray:
    """(n, 3) world positions of the cloth vertices."""
    d = env.sim.data._data
    m = env.sim.model._model
    f = mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_FLEX, NAME)
    a, n = m.flex_vertadr[f], m.flex_vertnum[f]
    return d.flexvert_xpos[a:a + n].copy()


def place(env, rng, c) -> dict:
    """Random planar pose: centre offset in cloth_xy_jitter, yaw in +-cloth_yaw_deg; with cloth_fold one side of
    the sheet is laid over the other along a random line (it then settles under gravity). Returns the pose."""
    m, bodies, qadr = _ids(env)
    d = env.sim.data._data
    p0 = m.body_pos[bodies].copy()                                         # rest positions (the flexcomp grid)
    ctr = p0.mean(0)
    jx, jy = (float(v) for v in c.cloth_xy_jitter)
    off = np.array([rng.uniform(-jx, jx), rng.uniform(-jy, jy), 0.0])
    yaw = float(np.radians(rng.uniform(-c.cloth_yaw_deg, c.cloth_yaw_deg)))
    R = np.array([[np.cos(yaw), -np.sin(yaw), 0], [np.sin(yaw), np.cos(yaw), 0], [0, 0, 1]])
    q = p0 - ctr
    fold = {}
    if c.cloth_fold:                                                       # one side is laid over the other along a random line
        a, o = rng.uniform(0, 2 * np.pi), rng.uniform(0.0, 0.04)
        e = np.array([np.cos(a), np.sin(a), 0.0])
        s = q @ e
        up = s > o
        q = q + np.outer(np.where(up, 2 * (o - s), 0.0), e) + np.outer(up * (2 * float(c.cloth_radius) + 0.002), [0, 0, 1.0])
        fold = dict(cloth_fold_deg=float(np.degrees(a)), cloth_fold_offset=float(o))
    target = q @ R.T + ctr + off
    if c.cloth_hidden:
        jn = env.thin_obj.joints[0]
        oq = env.sim.data.get_joint_qpos(jn).copy()
        t = float(c.thickness_mm) / 1000
        oq[:3] = [*(ctr + off)[:2] + rng.uniform(-0.04, 0.04, 2), env.table_offset[2] + t / 2]
        env.sim.data.set_joint_qpos(jn, oq)
        target[:, 2] += t + 0.001                                          # dropped over the box
        fold = dict(hidden_xy=[float(v) for v in oq[:2]], hidden_h=t)
    for k in range(3):
        d.qpos[qadr + k] = target[:, k] - p0[:, k]
    d.qvel[[m.jnt_dofadr[m.body_jntadr[b]] + k for b in bodies for k in range(3)]] = 0
    mujoco.mj_forward(m, d)
    return dict(cloth_dx=float(off[0]), cloth_dy=float(off[1]), cloth_yaw_deg=float(np.degrees(yaw)), **fold)


def lifted_fraction(env, dz: float = 0.03) -> float:
    """Fraction of the cloth vertices more than dz above the table."""
    return float((vertices(env)[:, 2] > env.table_z + dz).mean())


def held_vertices(env, margin: float = 0.004) -> int:
    """Ground truth: cloth vertices between the two finger pads (inside the pads' closing gap, along their face). G signal, never a
    model input."""
    m, d = env.sim.model._model, env.sim.data._data
    pads = [mujoco.mj_name2id(m, mujoco.mjtObj.mjOBJ_GEOM, f"gripper0_right_finger{i}_pad_collision") for i in (1, 2)]
    a, b = d.geom_xpos[pads[0]], d.geom_xpos[pads[1]]
    axis = b - a
    L = float(np.linalg.norm(axis))
    if L < 1e-6:
        return 0
    axis /= L
    R = d.geom_xmat[pads[0]].reshape(3, 3)
    half = m.geom_size[pads[0]]
    V = vertices(env) - a
    s = V @ axis
    rest = V - np.outer(s, axis)
    ok = (s > -margin) & (s < L + margin)
    for k in range(3):                                   # within the pad face along the two pad axes other than the closing axis
        if abs(R[:, k] @ axis) < 0.7:
            ok &= np.abs(rest @ R[:, k]) < half[k] + margin
    return int(ok.sum())


def perceive(env, rng, width: int = 320, height: int = 240, camera: str = "stereo_left", sigma_disp_px: float = 0.25,
             h_lo: float = 0.0012, h_hi: float = 0.06, smooth: int = 7, return_points: bool = False) -> dict | None:
    """Cloth from a noisy depth image (the noisy_depth model of thinobj/perception/depth.py: sigma_z = z^2 / (f B) sigma_d): points
    between h_lo and h_hi above the table, inside the table top. Returns centre (x, y), principal yaw, extents along the principal
    axes (long, short; m), the highest point (m above the table, robust 98th percentile) and the point count; None if too few points."""
    from thinobj.perception.depth import DepthCfg, _renderer, backproject, camera_pose
    c = DepthCfg(width=width, height=height, camera=camera)
    r = _renderer(env, c)
    r.update_scene(env.sim.data._data, camera=camera)
    r.enable_depth_rendering()
    depth = r.render().astype(np.float64)
    r.disable_depth_rendering()
    p, R, fovy = camera_pose(env, camera)
    f = 0.5 * height / np.tan(np.deg2rad(fovy) / 2)
    B = float(env.thin.stereo_baseline)
    depth = depth + rng.normal(size=depth.shape) * depth ** 2 / (f * B) * sigma_disp_px
    depth = ndimage.uniform_filter(depth, size=smooth)                # averages the per-pixel stereo noise (sigma / smooth)
    P, _ = backproject(depth, R, p, fovy, height, width)
    h = P[..., 2] - env.table_z
    hx, hy = (s / 2 for s in env.table_full_size[:2])
    ok = (h > h_lo) & (h < h_hi) & (np.abs(P[..., 0] - env.table_offset[0]) < hx - 0.01) & (np.abs(P[..., 1] - env.table_offset[1]) < hy - 0.01)
    ok = ndimage.binary_opening(ok, iterations=2)
    lab, n = ndimage.label(ok)
    if n == 0:
        return None
    ok = lab == (1 + int(np.argmax(ndimage.sum(ok, lab, range(1, n + 1)))))   # largest connected region = the cloth
    pts, h = P[ok], h[ok]
    if len(pts) < 300:                                   # flat cloth: ~3000 points; the parked rigid object: ~100
        return None
    ctr = pts[:, :2].mean(0)
    w, v = np.linalg.eigh(np.cov((pts[:, :2] - ctr).T))
    ax = v[:, 1]
    yaw = float(np.arctan2(ax[1], ax[0]))
    proj = (pts[:, :2] - ctr) @ v
    ext = np.percentile(proj, 98, axis=0) - np.percentile(proj, 2, axis=0)
    bias = np.asarray(getattr(env, "cloth_bias", (0.0, 0.0)))             # calibration error of the scene (randomize)
    ctr = ctr + bias
    out = dict(center=ctr, yaw=yaw, extent=ext[::-1].copy(), top=float(np.percentile(h, 98)), n=int(len(pts)))
    if return_points:                                    # (x, y, height above the table), subsampled
        sel = rng.permutation(len(pts))[:3000]
        out["pts"] = np.c_[pts[sel, :2] + bias, h[sel]]
    return out

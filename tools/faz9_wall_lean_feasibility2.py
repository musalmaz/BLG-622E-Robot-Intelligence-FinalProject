#!/usr/bin/env python
"""Phase 9.5 feasibility, probe 2: slide the object to the back wall, then press the fingertip on its top surface near the WALL edge and
drag toward the wall (friction above the far bottom corner gives a torque that should lift the near end). Grid: thickness x press depth x
offset from the far edge. Usage: PYTHONPATH=. python tools/faz9_wall_lean_feasibility2.py [wall height m, default 0.03]."""
import os, sys, itertools; os.environ.setdefault("MUJOCO_GL", "egl")
WALL_H = float(sys.argv[1]) if len(sys.argv) > 1 else 0.03
import numpy as np
from thinobj.config import load_config
from thinobj.control import primitives as P
from thinobj.control.arm import R_DOWN, ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.safety import contact_summary
from thinobj.env.scenarios import scene_override
from thinobj.experiments.runner import make_env
def tilt(env):
    R = env.sim.data.body_xmat[env.cube_body_id].reshape(3, 3); return float(np.degrees(np.arccos(np.clip(abs(R[2, 2]), 0, 1))))
res = []
for th, press, off, travel in itertools.product([2, 5], [0.002, 0.004, 0.006], [0.004, 0.010], [0.04]):
    cfg = load_config("configs/final.yaml", scene_override("card_drawer") + [f"env.thin.thickness_mm={th}", "env.thin.yaw_range_deg=[0,0]", "env.thin.drawer_gap_x=[0.07,0.08]", "env.thin.drawer_gap=[0.015,0.03]", f"env.thin.drawer_wall_height={WALL_H}", "ablation.perception=oracle"])
    env = make_env(cfg)
    for seed in (970000, 970001):
        env.reseed(seed); obs = env.reset(); ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=1)
        zt = env.table_z; hy = float(env.thin_obj.size[1]); t = th / 1000
        def run(g):
            mx = 0; fmax = 0
            for act in g:
                o, *_ = env.step(act); ctx.obs = o; mx = max(mx, tilt(env)); fmax = max(fmax, contact_summary(env)["robot_object"])
            return mx, fmax
        pos = env.sim.data.body_xpos[env.cube_body_id].copy()
        # 1) slide the object to the back wall (fingertip at the near edge, table level)
        st = np.array([pos[0], pos[1] + hy + 0.012, zt + 0.0095])
        run(P.move(ctx, np.array([st[0], st[1], zt + 0.08]), R_DOWN, 1.0, tol=0.01, max_steps=200))
        run(P.move(ctx, st, R_DOWN, 1.0, speed=0.3, tol=0.003, max_steps=200))
        gap = pos[1] - hy - env.drawer_inner["y"][0]
        run(P.move(ctx, st + np.array([0, -(0.012 + gap + 0.003), 0]), R_DOWN, 1.0, speed=0.15, tol=0.003, max_steps=250))
        run(P.move(ctx, ctx.obs["robot0_eef_pos"] + np.array([0, 0.01, 0.03]), R_DOWN, 1.0, tol=0.01, max_steps=80))
        pos = env.sim.data.body_xpos[env.cube_body_id].copy()
        far = pos[1] - hy
        # 2) fingertip on the top surface `off` from the far (wall) edge, pressed `press` into it, then pushed toward the wall
        top = np.array([pos[0], far + off, zt + 0.009 + t - press])
        run(P.move(ctx, top + np.array([0, 0, 0.02]), R_DOWN, 1.0, tol=0.004, max_steps=150))
        m1, f1 = run(P.move(ctx, top, R_DOWN, 1.0, speed=0.2, tol=0.002, max_steps=80))
        m2, f2 = run(P.move(ctx, top + np.array([0, -travel, 0.0]), R_DOWN, 1.0, speed=0.1, tol=0.003, max_steps=250))
        tb = tilt(env)
        run(P.move(ctx, ctx.obs["robot0_eef_pos"] + np.array([0, 0.02, 0.06]), R_DOWN, 1.0, tol=0.01, max_steps=80))
        for _ in range(30):
            o, *_ = env.step(np.zeros(env.action_dim)); ctx.obs = o
        r = dict(th=th, press=press, off=off, seed=seed, f_press=round(f1, 1), f_push=round(f2, 1), max_tilt=round(max(m1, m2), 1), before=round(tb, 1), final=round(tilt(env), 1), gap_mm=round(gap * 1e3, 1))
        print(r, flush=True); res.append(r)
    env.close()

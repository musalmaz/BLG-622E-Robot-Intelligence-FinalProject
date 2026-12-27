#!/usr/bin/env python
"""Baseline: the push of FlatLab's strategy A (robot_action_execution_module/data_collection/strategy_a.py, read 2026-12-26, re-implemented here, no code
copied) in our scene, on the same episodes as isaac/run_e2e.py --family flat --pool rigid_all.
  FlatLab: closed hand behind the object, moved towards the edge in steps of 5 cm (--step: finer steps, not theirs); after every step the TRUE object pose is read; stop when the centre is 3 cm
  before the edge, or when the next step would bring the hand closer than 1 cm. One push, no re-measurement, no second attempt. Its objects are about 16 cm
  long (half length 8 cm); the three lengths are scaled with the half length of our objects (3-5 cm).
  The grasp is not theirs (second hand pose fixed in their scene): hand motion of the push, measurement and grasp are those of our skill C, so only the decisions of the push differ.
  python isaac/run_flatlab_push.py --thickness 2 --seed0 991000 --out results/isaac/lrule/rigid2_flatlab"""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--thickness", type=float, required=True)
p.add_argument("--seed0", type=int, required=True)
p.add_argument("--n", type=int, default=1)
p.add_argument("--f-table-max", type=float, default=120.0)
p.add_argument("--spread", action="store_true", help="another seed (placement) for every object, not one per round of all objects")
p.add_argument("--step", type=float, default=0.05, help="m, FlatLab scale: 0.05 = theirs")
p.add_argument("--trace", action="store_true")
p.add_argument("--limit", type=int, default=0)
p.add_argument("--out", required=True)
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

import skill_c as C  # noqa: E402
import skills_ab as S  # noqa: E402
import closed_loop as CL  # noqa: E402
from perception import StereoRig, StereoSetup, texture_table  # noqa: E402
from run_pools import POOLS  # noqa: E402

HALF, START, STEP, STOP, HAND_STOP = 0.08, 0.03, a.step, 0.03, 0.01          # FlatLab, m


def say(env, s):
    t, q = env.object_state(), env.tcp()[0]
    return f"mm from the edge: hand {1000 * (q[1] - s.edge_y):.0f} (z {1000 * (q[2] - s.table_z):.1f}) object centre {1000 * (t.pos[1] - s.edge_y):.0f} (z {1000 * (t.pos[2] - s.table_z):.1f}) x {1000 * (t.pos[0] - q[0]):.0f} yaw {np.degrees(t.yaw):.0f}"


def push(ctx):
    c, env, s = ctx.cfg, ctx.env, ctx.env.object_state()
    ctx.state(refresh=True)                                  # unoccluded reference view
    h, gap = s.back_at(s.pos[0]), ctx.cl.push_contact_gap     # face behind the centre; hand centre to finger front
    k, z, x = h / HALF, s.table_z + c.push_height, s.pos[0]
    th = -np.deg2rad(c.push_tilt_deg)                        # hand motion of C (closed_loop.slide_verify): height, tilt, speed, command until the hand is there
    R = np.array([[1, 0, 0], [0, np.cos(th), -np.sin(th)], [0, np.sin(th), np.cos(th)]]) @ C.R_DOWN
    if not (yield from C.move_safe(ctx, np.array([x, s.pos[1] - s.back_extent() - 0.020, z]), R, 1.0, tol=0.006)):
        ctx.info["fail_reason"] = "push_unreachable"
        return False
    y, y_cmd = s.pos[1] - h - gap - START * k, env.tcp()[0][1]
    while env.object_state().pos[1] < s.edge_y - STOP * k:
        y += STEP * k
        if y >= s.edge_y - HAND_STOP * k:
            break
        for _ in range(300):
            if env.tcp()[0][1] >= y:
                break
            y_cmd += c.push_step
            env.step(np.array([x, y_cmd, z]), R, 1.0, speed=c.push_speed)
            yield
        ctx.info["push_steps"] = ctx.info.get("push_steps", 0) + 1
        if a.trace:
            print("[trace]", say(env, s), f"goal {1000 * (y - s.edge_y):.0f} k {k:.2f} h {1000 * h:.0f}", flush=True)
    if a.trace:
        print("[trace] end", say(env, s), flush=True)
    # clear view as in closed_loop.slide_verify: 4 cm back and up, again while the arm covers the object
    cur = env.tcp()[0].copy()
    away = np.array([cur[0], cur[1] - 0.04, s.table_z + c.transit_dz])
    yield from C.move(ctx, away, C.R_DOWN, 1.0, tol=0.01, max_steps=80)
    for _ in range(3):
        e = ctx.state(refresh=True)
        if ctx.fresh:
            break
        yield from C.move(ctx, away + [0, -0.04, 0.05], C.R_DOWN, 1.0, tol=0.02, max_steps=40)
    if a.trace:
        print("[trace] after the retreat", say(env, s), flush=True)
    ctx.info.update(fresh=bool(ctx.fresh), over_seen=float(e.best_pinch()[1]), over_true=float(env.object_state().best_pinch()[1]))
    if env.object_state().pos[2] < s.table_z - 0.05:
        ctx.info["fail_reason"] = "lost"
        return False
    return True


C.SKILL_C[0] = ("push", push)
objects = list(POOLS["rigid_all"])
env = S.SkillEnv(C.Cfg(object_pool=tuple(objects)), "flat")
env.cfg.thickness_mm, env.cfg.f_table_max = a.thickness, a.f_table_max
env.reset(a.seed0, objects[0])
texture_table(env)
rig = StereoRig(env, StereoSetup(dome=500.0, footprint="topray"))
for _ in range(60):
    env.world.render()
Base = C.Ctx
path, rows = a.out + ".jsonl", []
os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
for i in range(a.n):
    for obj in objects[: a.limit or None]:
        t0, seed = time.time(), a.seed0 + (i * len(objects) + objects.index(obj) if a.spread else i)

        def make(e):
            return CL.PCtx(e, rig, CL.ClCfg(), seed + 3)
        C.Ctx, was = make, env.reset
        env.reset = lambda s: was(s, obj)
        try:
            r = C.run_episode(env, seed)
        finally:
            C.Ctx, env.reset = Base, was
        r.update(asset=obj, thickness_mm=a.thickness, wall_s=time.time() - t0)
        rows.append(r)
        with open(path, "a") as f:
            f.write(json.dumps(r, default=float) + "\n")
        print(f"[flatlab] {obj:28s} {a.thickness:g} mm seed {seed}: {'OK  ' if r['success'] else 'FAIL'} {r['result']:26s} overhang {1000 * r.get('over_true', 0):.0f} seen {1000 * r.get('over_seen', 0):.0f} mm {r['wall_s']:.1f}s", flush=True)
print(f"[flatlab] SUMMARY {sum(r['success'] for r in rows)}/{len(rows)}", flush=True)
app.close()

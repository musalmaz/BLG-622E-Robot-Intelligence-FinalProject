#!/usr/bin/env python
"""Phase 9.5 feasibility, probe 3 (user idea): scoop from below with the open gripper, the wall as a stop.

1. slide the object to the back wall (closed fingertip at its near edge);
2. open the gripper (OPEN steps of closing from fully open), turn the hand so the fingers close in the vertical plane through the push
   direction, pitched down by beta: the LOWER finger leads toward the wall;
3. lower until a finger touches the table (contact force), back off `lift` mm, then slide toward the wall along the table: the lower
   fingertip should wedge under the object's near edge (the wall keeps the object from sliding away);
4. close (the upper finger presses the object onto the lower one), lift 6 cm, hold 1 s.
Measured: near-edge rise / tilt while sliding, grip width after closing, object height after the lift, safety violations.
PYTHONPATH=. python tools/faz9_scoop_feasibility.py -> results/faz9/scoop_feasibility.jsonl + summary
Live (needs a display): add --live [--speed 0.5]; one MuJoCo window per trial, SPACE pauses. Example (the single-wall test, one trial):
  PYTHONPATH=. python tools/faz9_scoop_feasibility.py --live --scene wall --beta 40 --open 0 --wall 0.03 --thick 5 --seeds 1 --out /tmp/scoop.jsonl"""
import argparse
import itertools
import json
import os

os.environ.setdefault("MUJOCO_GL", "egl")
import numpy as np
from robosuite.utils import transform_utils as T

from thinobj.config import load_config
from thinobj.control import primitives as P
from thinobj.control.arm import R_DOWN, R_PINCH, ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.safety import SafetyLayer, contact_summary
from thinobj.env.scenarios import scene_override
from thinobj.experiments.runner import make_env

p = argparse.ArgumentParser()
p.add_argument("--beta", type=float, nargs="+", default=[25, 40, 55], help="hand pitch below horizontal (deg)")
p.add_argument("--open", type=int, nargs="+", default=[0, 4], help="close increments from fully open (0 = 80 mm, 4 = ~48 mm)")
p.add_argument("--wall", type=float, nargs="+", default=[0.03, 0.06])
p.add_argument("--thick", type=float, nargs="+", default=[2, 5])
p.add_argument("--seeds", type=int, default=2)
p.add_argument("--mount", default="low", choices=["low", "high"])
p.add_argument("--scene", default="drawer", choices=["drawer", "wall", "wide"],
               help="drawer: 4 walls; wall: a single back wall on the open table (Phase 8 'basic'), no front wall in the hand's way")
p.add_argument("--out", default="results/faz9/scoop_feasibility.jsonl")
p.add_argument("--live", action="store_true", help="show each trial in a MuJoCo window (needs DISPLAY)")
p.add_argument("--speed", type=float, default=1.0, help="--live: 1 = real time, 0 = as fast as possible")
a = p.parse_args()


def tilt_deg(env):
    R = env.sim.data.body_xmat[env.cube_body_id].reshape(3, 3)
    return float(np.degrees(np.arccos(np.clip(abs(R[2, 2]), 0, 1))))


def scoop_R(ctx, target_xy, beta):
    """Fingers close in the vertical plane through the push (-y) direction, pitched down by beta, lower finger toward the wall."""
    Rh = ctx.arm.yawed(R_PINCH, target_xy)                   # approach -y, fingers close vertically
    lateral = np.array([1.0, 0.0, 0.0])
    best = None
    for sgn in (1, -1):
        Rt = T.quat2mat(T.axisangle2quat(sgn * np.radians(beta) * lateral)) @ Rh
        if Rt[2, 2] < 0 and (best is None or Rt[2, 2] < best[2, 2]):
            best = Rt
    return best


rows = []
LIVE = {"viewer": None, "paused": False}
if a.live:
    import time
    import mujoco
    import mujoco.viewer
    if not os.environ.get("DISPLAY"):
        raise SystemExit("--live needs a display (DISPLAY)")


def _key(k):
    if k == 32:
        LIVE["paused"] = not LIVE["paused"]


def live_sync(env, label=""):
    v = LIVE["viewer"]
    if v is None:
        return
    t0 = time.time()
    while LIVE["paused"] and v.is_running():
        v.sync()
        time.sleep(0.03)
    v.sync()
    if a.speed > 0:                                   # 0 = as fast as possible
        time.sleep(max(0.0, 1.0 / env.control_freq / a.speed - (time.time() - t0)))


for th, wall, beta, nopen in itertools.product(a.thick, a.wall, a.beta, a.open):
    if a.scene == "wide":                                  # wide_drawer scene preset (scenarios.py), wall height from --wall
        ov = scene_override("wide_drawer") + [f"env.thin.thickness_mm={th}", f"env.thin.drawer_wall_height={wall}"]
    elif a.scene == "drawer":
        ov = scene_override("card_drawer") + [f"env.thin.thickness_mm={th}", "env.thin.yaw_range_deg=[0,0]", "env.thin.drawer_gap_x=[0.07,0.08]",
                                              "env.thin.drawer_gap=[0.015,0.03]", f"env.thin.drawer_wall_height={wall}"]
    else:
        ov = ["env.thin.scenario=basic", "env.thin.shape=box", f"env.thin.thickness_mm={th}", "env.thin.yaw_range_deg=[0,0]",
              f"env.thin.wall_height={wall}", "env.thin.wall_gap=[0.02,0.04]"]
    ov.append("ablation.perception=oracle")
    if a.mount == "high":
        ov.append("env.thin.robot_base_z=0.52")
    cfg = load_config("configs/final.yaml", ov)
    env = make_env(cfg)
    for k in range(a.seeds):
        seed = 970000 + k
        env.reseed(seed)
        obs = env.reset()
        if a.live:
            if LIVE["viewer"] is not None:
                LIVE["viewer"].close()
            LIVE["viewer"] = mujoco.viewer.launch_passive(env.sim.model._model, env.sim.data._data, key_callback=_key)
            v = LIVE["viewer"]
            p0 = env.sim.data.body_xpos[env.cube_body_id]
            v.cam.lookat[:] = [p0[0], p0[1], env.table_z + 0.03]
            v.cam.distance, v.cam.azimuth, v.cam.elevation = 0.45, 0, -20       # from the side: the finger and the object edge
            print(f"LIVE: t={th:g} mm wall={wall * 100:g} cm beta={beta:g} open_steps={nopen} seed={seed}", flush=True)
        ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
        safety = SafetyLayer(cfg)
        zt = env.table_z
        hy = float(env.thin_obj.size[1])
        rec = dict(thickness_mm=th, wall=wall, beta=beta, open_steps=nopen, seed=seed)
        st = {"unsafe": None, "tilt": 0.0}

        def run(gen, check=True):
            for act in gen:
                if check and st["unsafe"] is None:
                    s = safety.check(env)
                    if s.violated:
                        st["unsafe"] = f"{s.reason}:{s.detail}"[:70]
                        return False
                o, *_ = env.step(act)
                ctx.obs = o
                st["tilt"] = max(st["tilt"], tilt_deg(env))
                live_sync(env)
            return True

        pos = env.sim.data.body_xpos[env.cube_body_id].copy()
        s0 = np.array([pos[0], pos[1] + hy + 0.012, zt + 0.0095])
        if a.scene in ("drawer", "wide"):
            wall_in = env.drawer_inner["y"][0]
        else:
            w = env.wall_info["wall_back"]
            wall_in = w["pos"][1] + w["size"][1]
        gap = pos[1] - hy - wall_in
        run(P.move(ctx, np.array([s0[0], s0[1], zt + 0.08]), R_DOWN, 1.0, tol=0.01, max_steps=200))
        run(P.move(ctx, s0, R_DOWN, 1.0, speed=0.3, tol=0.003, max_steps=200))
        run(P.move(ctx, s0 + np.array([0, -(0.012 + gap + 0.003), 0]), R_DOWN, 1.0, speed=0.15, tol=0.003, max_steps=250))
        pos = env.sim.data.body_xpos[env.cube_body_id].copy()
        near_y = pos[1] + hy
        rec["at_wall_mm"] = float((pos[1] - hy - wall_in) * 1e3)
        # turn the hand high above the drawer, open partially
        R = scoop_R(ctx, [pos[0], near_y], beta)
        up = np.array([pos[0], near_y + 0.06, zt + 0.14])
        run(P.move(ctx, up, R_DOWN, -1.0, tol=0.01, max_steps=200))
        run(P.move(ctx, up, R, -1.0, tol=0.01, max_steps=300))
        run(P.hold(ctx, 12, -1.0))
        for _ in range(nopen):
            act, *_ = ctx.arm.action(ctx.obs, up, R, 1.0)
            run([act])
        run(P.hold(ctx, 10, 0.0))
        rec["open_mm"] = float(ctx.obs["gripper_width"] * 1e3)
        # place the grip point so the lower fingertip lands ~2 cm in front of the near edge, then go down until a touch
        cdown = R[:, 1] if R[2, 1] < 0 else -R[:, 1]
        appr = R[:, 2]
        tip_target = np.array([pos[0], near_y + 0.02, zt + 0.01])
        grip = tip_target - appr * 0.0125 - cdown * (ctx.obs["gripper_width"] / 2 + 0.004)
        run(P.move(ctx, grip + np.array([0, 0, 0.03]), R, 0.0, tol=0.006, max_steps=250))
        touched = False
        g = ctx.obs["robot0_eef_pos"].copy()
        for i in range(120):
            cs = contact_summary(env)
            if cs["robot_table"] > 2.0 or cs["robot_object"] > 2.0:
                touched = True
                break
            g = g - np.array([0, 0, 0.0015])
            act, *_ = ctx.arm.action(ctx.obs, g, R, 0.0, speed=0.3)
            if not run([act]):
                break
        rec["touched"] = touched
        rec["lowest_pad_mm"] = float((min(env.sim.data.geom_xpos[env.sim.model.geom_name2id(n)][2] for n in ("gripper0_right_finger1_pad_collision", "gripper0_right_finger2_pad_collision")) - zt) * 1e3)
        z_touch = ctx.obs["robot0_eef_pos"][2]
        tilt0 = tilt_deg(env)
        if touched and not st["unsafe"]:
            cur = ctx.obs["robot0_eef_pos"].copy() + np.array([0, 0, 0.0007])
            run(P.move(ctx, cur, R, 0.0, speed=0.2, tol=0.002, max_steps=20))
            cur = ctx.obs["robot0_eef_pos"].copy()
            run(P.move(ctx, cur + np.array([0, -0.045, 0]), R, 0.0, speed=0.12, tol=0.003, max_steps=250))
        rec["tilt_slide"] = st["tilt"]
        rec["obj_h_after_slide_mm"] = float(env.object_height() * 1e3)
        if not st["unsafe"]:
            cur = ctx.obs["robot0_eef_pos"].copy()
            for _ in range(25):
                act, *_ = ctx.arm.action(ctx.obs, cur, R, 1.0)
                run([act])
            rec["grip_mm"] = float(ctx.obs["gripper_width"] * 1e3)
            run(P.move(ctx, cur + np.array([0, 0.01, 0.06]), R, 1.0, speed=0.2, tol=0.01, max_steps=150), check=False)
            run(P.hold(ctx, 20, 1.0), check=False)
            rec["obj_h_after_lift_mm"] = float(env.object_height() * 1e3)
        rec["unsafe"] = st["unsafe"]
        rec["max_tilt"] = st["tilt"]
        rec["lifted"] = rec.get("obj_h_after_lift_mm", 0) > 30
        rows.append(rec)
        if a.live:
            for _ in range(int(1.5 * env.control_freq)):
                live_sync(env)
        print(json.dumps({k: (round(v, 1) if isinstance(v, float) else v) for k, v in rec.items()}), flush=True)
    env.close()
os.makedirs(os.path.dirname(a.out), exist_ok=True)
with open(a.out, "w") as f:
    f.writelines(json.dumps(r) + "\n" for r in rows)
print("\nsummary:")
for key, grp in itertools.groupby(rows, key=lambda r: (r["thickness_mm"], r["wall"], r["beta"], r["open_steps"])):
    g = list(grp)
    print(f"  t={key[0]:g} wall={key[1] * 100:g}cm beta={key[2]:g} open={key[3]}: lifted {sum(r['lifted'] for r in g)}/{len(g)}, "
          f"max tilt {[round(r['max_tilt']) for r in g]}, grip {[round(r.get('grip_mm', -1), 1) for r in g]}, "
          f"unsafe {[r['unsafe'] for r in g if r['unsafe']]}")

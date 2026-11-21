#!/usr/bin/env python
"""Phase 9: watch the skill scenes LIVE in a MuJoCo window (needs a display, DISPLAY set).

Each episode: reset -> scene probe (perception) -> skill selection -> the selected skill runs in the window. The terminal prints the
measured scene features, every skill's applicability (with the failed conditions) and the result. When no skill applies (`infeasible`,
e.g. the drawer / pen holder before B and D exist) the scene is shown standing still for --hold seconds.
Keys in the MuJoCo window: SPACE = pause / resume, N = next episode, ESC / close the window = quit. The mouse rotates / zooms as usual.

  python run_skills_live.py --scene pen_table                         # pen lying on the table, auto selection (A)
  python run_skills_live.py --scene plate_table --perception sgbm      # raised-rim plate, stereo perception
  python run_skills_live.py --scene flat_table --shape box --thickness 2   # book on the open table (C, the Phase 8 system)
  python run_skills_live.py --scene flat_table --shape disk --thickness 10 # thick disk: A is selected
  python run_skills_live.py --scene card_drawer                       # drawer: no skill applies (D out of scope) -> infeasible, scene is shown
  python run_skills_live.py --scene pen_holder --camera stereo_top_left
  python run_skills_live.py --scene pen_table --skill edge_slide       # force a skill whatever the selector says
"""
import argparse
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--scene", default="pen_table")
p.add_argument("--shape", default=None, help="default: the scene's shape (flat_table: box)")
p.add_argument("--thickness", type=float, default=None, help="mm; default: the scene's middle thickness")
p.add_argument("--skill", default="auto")
p.add_argument("--perception", default="oracle", choices=["oracle", "noisy_depth", "sgbm", "ffs"])
p.add_argument("--monitor", default="rule", choices=["none", "rule", "learned"], help="closed loop of the edge slide (C)")
p.add_argument("--seed", type=int, default=0)
p.add_argument("--episodes", type=int, default=5)
p.add_argument("--speed", type=float, default=1.0, help="1 = real time, 0 = as fast as possible")
p.add_argument("--camera", default="free", help="start camera: free (mouse) or a model camera (frontview, stereo_left, stereo_top_left, ...)")
p.add_argument("--hold", type=float, default=4.0, help="seconds to show a scene where no skill applies")
p.add_argument("--max-steps", type=int, default=2400)
p.add_argument("--config", default="configs/final.yaml")
p.add_argument("overrides", nargs="*")
a = p.parse_args()
if not os.environ.get("DISPLAY"):
    raise SystemExit("no DISPLAY: the live window needs a screen. Headless: python tools/preview_skill_scenes.py (PNG).")
# perception renders stay on EGL; a second GLFW context next to robosuite's own window crashes (Phase 3), so the window is
# mujoco.viewer.launch_passive
os.environ.setdefault("MUJOCO_GL", "egl")

import mujoco
import mujoco.viewer
import numpy as np

from thinobj.config import load_config
from thinobj.env.scenarios import SKILL_SCENES, scene_override
from thinobj.experiments.runner import make_env
from thinobj.skills import make_skills
from thinobj.skills.runner import finish_row, prepare_skill_episode

if a.scene not in SKILL_SCENES:
    raise SystemExit(f"unknown scene {a.scene!r}; choose from {sorted(SKILL_SCENES)}")
ths = SKILL_SCENES[a.scene][2]
th = a.thickness if a.thickness is not None else ths[len(ths) // 2]
ov = scene_override(a.scene) + [f"env.thin.thickness_mm={th}", f"ablation.monitor={a.monitor}",
                                f"ablation.recovery_on={str(a.monitor != 'none').lower()}"]
if a.shape:
    ov.append(f"env.thin.shape={a.shape}")
ov += (["ablation.perception=" + a.perception] if a.perception in ("oracle", "noisy_depth") else
       ["ablation.perception=stereo", f"perception.stereo_method={a.perception}"])
cfg = load_config(a.config, ov + a.overrides)
env = make_env(cfg)
skills = make_skills()
dt = 1.0 / cfg.env.control_freq
state = {"paused": False, "next": False}


def on_key(key):
    if key == 32:                       # space
        state["paused"] = not state["paused"]
    elif key in (ord("N"), ord("n")):
        state["next"] = True


def fmt(v):
    return f"{v * 1e3:.1f} mm" if isinstance(v, float) and abs(v) < 1 else v


quit_all = False
try:
    for ep in range(a.episodes):
        seed = a.seed + ep
        ctx, fsm, row = prepare_skill_episode(env, cfg, skills, seed, a.skill)
        f = row["features"] or {}
        print(f"\n=== episode {ep + 1}/{a.episodes}  scene {a.scene}  seed {seed}  perception {a.perception}", flush=True)
        if f:
            print(f"  measured: {f['shape']} ({f['cross_section']}, {f['pose']})  h_e={fmt(f['h_e'])}  L={fmt(f['L'])}  W={fmt(f['W'])}  "
                  f"d_edge={fmt(f['d_edge'])}  edge_blocked={f['edge_blocked']}  camera={f['extra'].get('camera', '-')}", flush=True)
        for n, ap in row["applicable"].items():
            print(f"  {n:13s} {'applicable' if ap['ok'] else 'NOT applicable: ' + ', '.join(ap['reasons'])}", flush=True)
        print(f"  -> skill: {row['skill'] or 'none (infeasible)'}", flush=True)
        model, data = env.sim.model._model, env.sim.data._data
        viewer = mujoco.viewer.launch_passive(model, data, key_callback=on_key)   # reset reloads the model: one window per episode
        if a.camera != "free":
            try:
                viewer.cam.type, viewer.cam.fixedcamid = mujoco.mjtCamera.mjCAMERA_FIXED, model.camera(a.camera).id
            except KeyError:
                print(f"  (no camera {a.camera!r}, free camera)")
        else:
            viewer.cam.lookat[:] = [f.get("pos", [0, 0.2])[0] if f else 0.0, f.get("pos", [0, 0.2])[1] if f else 0.2, env.table_z + 0.03]
            viewer.cam.distance, viewer.cam.azimuth, viewer.cam.elevation = 0.7, 60, -30
        state["next"] = False
        steps = 0
        if fsm is None:
            t_end = time.time() + a.hold
            while time.time() < t_end and viewer.is_running() and not state["next"]:
                viewer.sync()
                time.sleep(0.03)
        else:
            phase = None
            while steps < a.max_steps and viewer.is_running() and not state["next"]:
                t0 = time.time()
                if state["paused"]:
                    viewer.sync()
                    time.sleep(0.03)
                    continue
                name = fsm.states[fsm.idx][0] if fsm.idx < len(fsm.states) else "done"
                if name != phase:
                    print(f"  step {steps:4d}: {name}", flush=True)
                    phase = name
                act = fsm.step()
                if act is None:
                    break
                obs, *_ = env.step(act)
                ctx.obs = obs
                steps += 1
                viewer.sync()
                if a.speed > 0:
                    time.sleep(max(0.0, dt / a.speed - (time.time() - t0)))
            row = finish_row(env, ctx, fsm, row, steps)
            print(f"  result: {row['result']}  success={row['success']}  steps={steps}  {row.get('info', {})}", flush=True)
            t_end = time.time() + 1.5
            while time.time() < t_end and viewer.is_running():
                viewer.sync()
                time.sleep(0.03)
        quit_all = not viewer.is_running()
        viewer.close()
        if quit_all:
            break
finally:
    env.close()

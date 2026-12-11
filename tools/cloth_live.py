#!/usr/bin/env python
"""Watch cloth pinch attempts (skill G) live in a MuJoCo window and leave feedback after each one (needs a display).

Default: one fixed pinch per scene, no learned model. --learned: the closed loop of the final evaluation (gru_learned of
tools/run_cloth_final.sh): GRU monitor, on an alarm release, look again and pinch where the learned recovery says, up to 3 attempts. The hand goes down until it feels solid ground (joint torques), then presses --press mm and closes.
Robot base at table height (the low base of the other skills cannot lift above ~8 cm here).

  PYTHONPATH=. python tools/cloth_live.py                                  # 3 mm cloth, centre pinch, 6 scenes
  PYTHONPATH=. python tools/cloth_live.py --strategy edge                  # squeeze the edge
  PYTHONPATH=. python tools/cloth_live.py --cloth thick --speed 0.3        # 6 mm cloth, slow motion
  PYTHONPATH=. python tools/cloth_live.py --fold                           # cloth folded along a random line
  PYTHONPATH=. python tools/cloth_live.py --hard                           # random difficulty, as in cloth_eval.py --hard (--cloth / --fold ignored)
  PYTHONPATH=. python tools/cloth_live.py --hard --seeds 780001 780010     # chosen scenes
  PYTHONPATH=. python tools/cloth_live.py --learned --hard --seeds 833008 831002 831003   # learned monitor + recovery, scenes with alarms

Window: SPACE pause / continue, UP / DOWN faster / slower, mouse = camera. The red ball is the pinch target (orange: retry).
Terminal, after each attempt: Enter = next scene, r = repeat this scene, q = quit, any other text = saved as feedback, then next.
Feedback goes to --out (one JSON line per attempt that got a comment)."""
import argparse
import json
import os
import sys
import time

os.environ.setdefault("MUJOCO_GL", "egl")
import mujoco
import mujoco.viewer
import numpy as np

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.safety import SafetyLayer
from thinobj.env import cloth as C
from thinobj.experiments.runner import make_env
from thinobj.skills import cloth_pinch as G

CLOTHS = {"thin": ["env.thin.cloth_radius=0.00075", "env.thin.cloth_bend_thickness=0.0015"], "normal": [], "thick": ["env.thin.cloth_radius=0.003"]}

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
p.add_argument("--cloth", default="normal", choices=list(CLOTHS), help="thin: 1.5 mm, normal: 3 mm, thick: 6 mm")
p.add_argument("--strategy", default="centre", choices=["centre", "edge"])
p.add_argument("--press", type=float, default=G.Theta().press * 1000, help="commanded depth below the felt contact while closing (mm)")
p.add_argument("--fold", action="store_true", help="start folded along a random line (slower physics)")
p.add_argument("--hard", action="store_true", help="random thickness, friction, fold, hidden box and perception error per scene")
p.add_argument("--seeds", type=int, nargs="+", help="scene seeds to show (instead of --seed0 / --n)")
p.add_argument("--learned", action="store_true", help="learned monitor + learned recovery, up to 3 attempts (--strategy / --yaw ignored)")
p.add_argument("--models", default="data/cloth_hard", help="--learned: folder of monitor.pt and recovery.pkl")
p.add_argument("--p-fail", type=float, default=0.97, help="--learned: alarm only if P(failure) is above this")
p.add_argument("--yaw", type=float, default=0.0, help="closing direction relative to the cloth's long axis (deg)")
p.add_argument("--seed0", type=int, default=730000)
p.add_argument("--n", type=int, default=6)
p.add_argument("--speed", type=float, default=1.0, help="1 = real time at most (the cloth physics may be slower), 0 = no waiting")
p.add_argument("--out", default="results/cloth_live/feedback.jsonl")
a = p.parse_args()
seeds = a.seeds or [a.seed0 + i for i in range(a.n)]
if not os.environ.get("DISPLAY"):
    raise SystemExit("needs a display (DISPLAY is not set)")

ui = dict(viewer=None, paused=False, speed=a.speed, last=time.time())


def on_key(k):
    if k == 32:                                           # space
        ui["paused"] = not ui["paused"]
    elif k in (265, 264):                                 # up, down
        ui["speed"] = float(np.clip((ui["speed"] or 1.0) * (1.5 if k == 265 else 1 / 1.5), 0.05, 5))
        print(f"  speed {ui['speed']:.2f}", flush=True)


class Closed(Exception):
    pass


def sync(env):
    v = ui["viewer"]
    if v is None:
        return
    while ui["paused"] and v.is_running():
        time.sleep(0.03)
    if not v.is_running():
        raise Closed
    v.sync()
    if ui["speed"] > 0:
        time.sleep(max(0.0, 1.0 / env.control_freq / ui["speed"] - (time.time() - ui["last"])))
    ui["last"] = time.time()


def open_viewer(env):
    v = mujoco.viewer.launch_passive(env.sim.model._model, env.sim.data._data, key_callback=on_key,
                                     show_left_ui=False, show_right_ui=False)
    with v.lock():
        v.cam.lookat[:] = [0.0, 0.12, env.table_z + 0.04]
        v.cam.distance, v.cam.azimuth, v.cam.elevation = 0.75, 35, -22
        v.opt.geomgroup[0] = 0                            # collision geoms hidden, visual geoms shown
        v.opt.geomgroup[1] = 1
    ui["viewer"], ui["last"] = v, time.time()


def close_viewer():
    if ui["viewer"] is not None:
        ui["viewer"].close()
        ui["viewer"] = None


def mark(pos, rgba=(1, 0.1, 0.1, 0.8)):
    v = ui["viewer"]
    with v.lock():
        mujoco.mjv_initGeom(v.user_scn.geoms[0], mujoco.mjtGeom.mjGEOM_SPHERE, np.array([0.004, 0, 0]), np.asarray(pos, float),
                            np.eye(3).ravel(), np.array(rgba, np.float32))
        v.user_scn.ngeom = 1


cfg = load_config("configs/final.yaml", C.SCENE + CLOTHS[a.cloth] + [f"env.thin.cloth_fold={str(a.fold).lower()}"])
env = make_env(cfg)
raw_step = env.step


def step(act):
    out = raw_step(act)
    sync(env)
    return out


env.step = step                                           # every control step of the skill is shown


if a.learned:
    from thinobj.monitor import cloth as M
    monitor = M.load_monitor(f"{a.models}/monitor.pt", a.p_fail)
    recovery = M.load_recovery(f"{a.models}/recovery.pkl", nominal=G.Theta(press=a.press / 1000))
    raw_attempt = G.attempt

    def attempt(ctx, *args, **kw):                        # report each attempt when it ends, before the hand releases
        r = raw_attempt(ctx, *args, **kw)
        w = float(np.ravel(ctx.obs["gripper_width"])[0]) * 1000
        if r["result"] == "alarm":
            phase = G.PHASES[int(r["X"][-1][:len(G.PHASES)].argmax())]
            print(f"    ALARM: {M.CLASSES[r['alarm_class']]} in phase {phase}, gripper {w:.1f} mm", flush=True)
        else:
            print(f"    no alarm, result {r['result']}, gripper {w:.1f} mm", flush=True)
        return r

    G.attempt = attempt


def run_learned(ctx, seed):
    """Same random streams and settings as tools/cloth_eval.py --cond learned."""
    rng = np.random.default_rng(seed + 1)

    def policy(per, k, hist):
        th = recovery(per, k, hist, rng)
        xy, _, _ = G.target_of(per, th, env.table_z)
        mark([xy[0], xy[1], env.table_z + 0.01], (1, 0.55, 0, 0.9) if k else (1, 0.1, 0.1, 0.8))
        print(f"  attempt {k + 1} ({'learned recovery' if k else 'nominal pinch'}): {th.u * 1000:+.0f} / {th.v * 1000:+.0f} mm from the cloth centre, "
              f"press {th.press * 1000:.1f} mm, yaw {np.degrees(th.yaw):.0f} deg", flush=True)
        return th

    ep = G.run_episode(ctx, SafetyLayer(cfg), rng, policy, monitor=monitor, max_attempts=3, confirm=12)
    return dict(result="lifted" if ep["success"] else ep["attempts"][-1]["result"], attempts=[r["result"] for r in ep["attempts"]],
                alarms=[M.CLASSES[r["alarm_class"]] for r in ep["attempts"] if r.get("alarm_class")])


def run(seed):
    close_viewer()                                        # reset reloads the model: one window per attempt
    env.reseed(seed)
    if a.hard:
        d = C.randomize(env, np.random.default_rng(seed + 5))
        print(f"  {'folded' if d['fold'] else 'box under the cloth' if d['hidden'] else 'flat'}, thickness {d['radius'] * 2000:.1f} mm, "
              f"finger friction {d['pad_friction']:.2f}, perception error {np.hypot(*d['bias']) * 1000:.0f} mm", flush=True)
    obs = env.reset()
    open_viewer(env)
    for _ in range(20):
        obs, *_ = env.step(np.zeros(env.action_dim))
    ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
    if a.learned:
        out = run_learned(ctx, seed)
        if out["result"] == "lifted":
            for _ in range(20):
                env.step(np.r_[np.zeros(env.action_dim - 1), 1.0])
        return out
    per = C.perceive(env, np.random.default_rng(seed + 1), return_points=True)
    if per is None:
        return dict(result="no_cloth")
    th = G.Theta(u=per["extent"][0] / 2 - 0.01 if a.strategy == "edge" else 0.0, yaw=float(np.radians(a.yaw)))
    th.press = a.press / 1000
    xy, _, _ = G.target_of(per, th, env.table_z)
    mark([xy[0], xy[1], env.table_z + 0.01])
    r = G.attempt(ctx, SafetyLayer(cfg), per, th)
    out = dict(result=r["result"], detail=r.get("detail", ""), felt_tip_mm=round(r.get("felt", {}).get("z", float("nan")) * 1000, 1), lifted_fraction=round(float(C.lifted_fraction(env)), 2),
               gripper_mm=round(float(np.ravel(ctx.obs["gripper_width"])[0]) * 1000, 1))
    for _ in range(20):                                   # keep holding so the result can be seen
        env.step(np.r_[np.zeros(env.action_dim - 1), 1.0])
    return out


ok = n = 0
i = 0
try:
    while i < len(seeds):
        seed = seeds[i]
        print(f"\n[{i + 1}/{len(seeds)}] seed {seed}: {'learned monitor + recovery' if a.learned else a.strategy}, press {a.press:g} mm" + ("" if a.hard else f", cloth {a.cloth}, folded {a.fold}"), flush=True)
        res = run(seed)
        n += 1
        ok += res["result"] == "lifted"
        print(f"  -> {res}   total lifted {ok}/{n}", flush=True)
        ans = input("  feedback (Enter next, r repeat, q quit): ").strip() if sys.stdin.isatty() else ""
        if ans == "q":
            break
        if ans == "r":
            continue
        if ans:
            os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
            with open(a.out, "a") as f:
                f.write(json.dumps(dict(seed=seed, cloth=a.cloth, hard=a.hard, learned=a.learned, strategy=a.strategy, press_mm=a.press, fold=a.fold, yaw_deg=a.yaw, **res, feedback=ans),
                                   ensure_ascii=False) + "\n")
            print(f"  saved to {a.out}", flush=True)
        i += 1
except Closed:
    print("window closed", flush=True)
except (KeyboardInterrupt, EOFError):
    print()
close_viewer()
print(f"lifted {ok}/{n}", flush=True)
env.close()

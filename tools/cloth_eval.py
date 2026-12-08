#!/usr/bin/env python
"""Cloth skill G evaluation on fresh seeds (740000+), noisy-depth perception. Conditions:
  open      nominal theta (cloth centre, pressed --press mm below the felt contact, closing axis along the long axis), one attempt, no monitor
  repeat    learned monitor; after an alarm retry with the nominal theta on the re-perceived cloth (recovery without learning)
  learned   learned monitor; after an alarm retry with the learned recovery (success model over theta)
  learned1  as learned, and the first attempt is also chosen by the success model
  rule      width-threshold monitor (opening below a threshold fitted on the training data in close/lift) + learned recovery: the rule-based comparison
  rule_repeat  width-threshold monitor + nominal theta again
--press sets the nominal press depth, --p-fail the learned monitor's failure probability threshold, --tag the output name.
Up to 3 attempts. One JSON line per episode in --out/<cond>.jsonl (resumable).
  PYTHONPATH=. python tools/cloth_eval.py --cond learned --n 60"""
import argparse
import json
import os
import time

os.environ.setdefault("MUJOCO_GL", "egl")
import numpy as np

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.safety import SafetyLayer
from thinobj.env.cloth import SCENE, randomize
from thinobj.experiments.runner import make_env
from thinobj.monitor import cloth as M
from thinobj.skills import cloth_pinch as G

p = argparse.ArgumentParser()
p.add_argument("--cond", required=True, choices=["open", "repeat", "learned", "learned1", "rule", "rule_repeat"])
p.add_argument("--n", type=int, default=60)
p.add_argument("--seed0", type=int, default=740000)
p.add_argument("--models", default="data/cloth")
p.add_argument("--out", default="results/cloth")
p.add_argument("--max-new", type=int, default=40)
p.add_argument("--confirm", type=int, default=12, help="consecutive alarm steps (tools/cloth_train.py replay: 12 = fewest false alarms, no missed failure)")
p.add_argument("--press", type=float, default=G.Theta().press * 1000, help="nominal press depth (mm)")
p.add_argument("--p-fail", type=float, default=None, help="learned monitor: alarm only if P(failure) is above this (default: most likely class)")
p.add_argument("--tag", default=None, help="output name (default: the condition)")
p.add_argument("--set", nargs="*", default=[])
p.add_argument("--hard", action="store_true", help="random difficulty per episode (thinobj/env/cloth.py randomize)")
a = p.parse_args()


class WidthRule:
    """Rule monitor for comparison: from the close phase on, an opening below thr = miss (close) / slip (lift, hold)."""

    def __init__(self, thr):
        self.thr = thr

    def reset(self):
        pass

    def step(self, x):
        ph = int(np.argmax(x[:M.N_PH]))
        if ph < 2 or (ph == 2 and x[M.N_PH] < 0.5):
            return 0
        if ph >= 3 and x[M.N_PH + 1] > G.BLOCKED_W:
            return 3
        if x[M.N_PH + 1] < self.thr:
            return 1 if ph == 2 else 2
        return 0


os.makedirs(a.out, exist_ok=True)
tag = a.tag or a.cond
nominal = G.Theta(press=a.press / 1000)
path = f"{a.out}/{tag}.jsonl"
done = set()
if os.path.exists(path):
    done = {json.loads(l)["seed"] for l in open(path)}
cfg = load_config("configs/final.yaml", [*SCENE, *a.set])
env = make_env(cfg)
monitor = None if a.cond == "open" else (WidthRule(json.load(open(f"{a.models}/rule.json"))["thr"]) if a.cond.startswith("rule") else M.load_monitor(f"{a.models}/monitor.pt", a.p_fail))
rec = None if a.cond in ("open", "repeat", "rule_repeat") else M.load_recovery(f"{a.models}/recovery.pkl", first=(a.cond == "learned1"), nominal=nominal)
new = 0
with open(path, "a") as out:
    for i in range(a.n):
        seed = a.seed0 + i
        if seed in done:
            continue
        t0 = time.time()
        env.reseed(seed)
        diff = randomize(env, np.random.default_rng(seed + 5)) if a.hard else {}
        obs = env.reset()
        for _ in range(20):
            obs, *_ = env.step(np.zeros(env.action_dim))
        ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
        rng = np.random.default_rng(seed + 1)
        policy = (lambda per, k, h: nominal) if rec is None else (lambda per, k, h: rec(per, k, h, rng))
        ep = G.run_episode(ctx, SafetyLayer(cfg), rng, policy, monitor=monitor, max_attempts=1 if a.cond == "open" else 3,
                             confirm=a.confirm)
        row = dict(seed=seed, cond=tag, success=ep["success"], n_attempts=len(ep["attempts"]),
                   results=[r["result"] for r in ep["attempts"]],
                   true_class=[int(r["labels"].max()) if len(r.get("labels", [])) else -1 for r in ep["attempts"]],
                   alarm_class=[r.get("alarm_class") for r in ep["attempts"]],
                   theta=[r.get("theta") for r in ep["attempts"]], cloth_pose=env.cloth_pose, difficulty=diff, sec=round(time.time() - t0, 1))
        out.write(json.dumps(row) + "\n")
        out.flush()
        print(f"{tag} seed {seed} success {ep['success']} {row['results']} true {row['true_class']} alarm {row['alarm_class']}", flush=True)
        new += 1
        if new >= a.max_new:
            break
    else:
        print("done", flush=True)
env.close()

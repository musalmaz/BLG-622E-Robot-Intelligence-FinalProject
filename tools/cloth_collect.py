#!/usr/bin/env python
"""Cloth pinch-gather (skill G) training data: random theta per attempt, up to 3 attempts per episode (retry decided by the ground
truth: data collection only), noisy-depth cloth perception. One pickle per episode in --out (resumable: existing episodes are skipped).
Used to train the learned failure monitor and the learned recovery (success model over theta): tools/cloth_train.py.
  PYTHONPATH=. python tools/cloth_collect.py --n 300 --seed0 700000 --out data/cloth/train"""
import argparse
import os
import pickle
import time

os.environ.setdefault("MUJOCO_GL", "egl")
import numpy as np

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.safety import SafetyLayer
from thinobj.env.cloth import SCENE, randomize
from thinobj.experiments.runner import make_env
from thinobj.skills import cloth_pinch as G

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=300)
p.add_argument("--seed0", type=int, default=700000)
p.add_argument("--attempts", type=int, default=3)
p.add_argument("--out", default="data/cloth/train")
p.add_argument("--max-new", type=int, default=40, help="exit after this many new episodes (the caller restarts: renderer memory)")
p.add_argument("--policy", default="random", help="random | mixed:<recovery.pkl>:<p> (with probability p the theta is chosen by the "
               "learned success model, else random: a simple active-learning round that adds lifts and the model's own mistakes)")
p.add_argument("--set", nargs="*", default=[])
p.add_argument("--hard", action="store_true", help="random difficulty per episode (thinobj/env/cloth.py randomize)")
a = p.parse_args()

os.makedirs(a.out, exist_ok=True)
if a.policy.startswith("mixed:"):
    from thinobj.monitor.cloth import load_recovery
    _, rec_path, p_model = a.policy.split(":")
    rec = load_recovery(rec_path, first=True)

    def policy(rng):
        def f(per, k, hist):
            if rng.random() < float(p_model):
                th = rec(per, k, hist, rng)
                th.source = "model"
                return th
            return G.random_theta(rng)
        return f
else:
    def policy(rng):
        return lambda per, k, hist: G.random_theta(rng)
cfg = load_config("configs/final.yaml", [*SCENE, *a.set])
env = make_env(cfg)
new = 0
for i in range(a.n):
    seed = a.seed0 + i
    path = os.path.join(a.out, f"ep_{seed}.pkl")
    if os.path.exists(path):
        continue
    t0 = time.time()
    env.reseed(seed)
    diff = randomize(env, np.random.default_rng(seed + 5)) if a.hard else {}
    obs = env.reset()
    for _ in range(20):
        obs, *_ = env.step(np.zeros(env.action_dim))
    ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
    rng = np.random.default_rng(seed)
    ep = G.run_episode(ctx, SafetyLayer(cfg), rng, policy(rng), monitor=None,
                       max_attempts=a.attempts, retry_on="gt")
    ep.update(seed=seed, cloth_pose=env.cloth_pose, difficulty=diff)
    with open(path, "wb") as f:
        pickle.dump(ep, f)
    res = [(r["result"], int(r["labels"].max()) if len(r.get("labels", [])) else -1) for r in ep["attempts"]]
    print(f"seed {seed} success {ep['success']} attempts {res} {time.time() - t0:.0f} s", flush=True)
    new += 1
    if new >= a.max_new:
        break
else:
    print("done", flush=True)
env.close()

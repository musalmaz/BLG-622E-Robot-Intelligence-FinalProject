#!/usr/bin/env python
"""Phase 6: success with / without closed-loop correction on the SAME perturbed episodes (same seeds, shapes, thicknesses,
perturbations as the Phase 4 split of that name). Conditions (--cond):
  off      recovery_on=false (no correction; = Phase 4 data collection)
  fsm      correction triggered only by the primitives' own failures (no monitor)
  rule     correction triggered by the rule-based monitor (+ primitive failures)
  learned  correction triggered by the learned GRU monitor (+ primitive failures)
Per-episode results are appended to results/faz6/<split>_<cond>.jsonl (resumable; exits after --max-new new episodes because the
process leaks memory, so the caller reruns it until it reports `done`).
  python eval_recovery.py --split test_seen --cond learned --n 200"""
import argparse
import json
import os

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
p = argparse.ArgumentParser()
p.add_argument("--split", default="test_seen", choices=["test_seen", "test_unseen"])
p.add_argument("--cond", required=True, choices=["off", "fsm", "rule", "learned"])
p.add_argument("--n", type=int, default=200)
p.add_argument("--p-nominal", type=float, default=0.25)
p.add_argument("--max-new", type=int, default=25)
p.add_argument("--max-steps", type=int, default=2400)
p.add_argument("--out", default="results/faz6")
a = p.parse_args()

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.recovery import make_fsm
from thinobj.data.perturb import sample
from thinobj.env.pools import override
from thinobj.experiments.runner import make_env

SEED0 = dict(test_seen=300000, test_unseen=400000)[a.split]
UNSEEN = a.split == "test_unseen"
THICK = [3, 7] if UNSEEN else [2, 5, 10]
path = f"{a.out}/{a.split}_{a.cond}.jsonl"
os.makedirs(a.out, exist_ok=True)
done = set()
if os.path.exists(path):
    done = {json.loads(l)["seed"] for l in open(path) if l.strip()}
envs = {}


def get_env(shape, th):
    k = (shape, th)
    if k not in envs:
        ov = [f"env.thin.thickness_mm={th}", f"env.thin.shape={shape}", "control.overhang_mode=adaptive",
              "ablation.perception=noisy_depth", f"ablation.recovery_on={'false' if a.cond == 'off' else 'true'}",
              f"ablation.monitor={'none' if a.cond in ('off', 'fsm') else a.cond}",
              *override("unseen_all" if UNSEEN else "seen")]
        if UNSEEN:
            ov.append("env.thin.size_scale_range=[1.2,1.35]")
        cfg = load_config("configs/oracle.yaml", ov)
        envs[k] = (cfg, make_env(cfg))
    return envs[k]


new = 0
for e in range(a.n):
    seed = SEED0 + e
    rng = np.random.default_rng([SEED0, e])               # same draws as collect_failures.py
    shape = str(rng.choice(["box", "disk"]))
    th = int(rng.choice(THICK))
    pert, fams = sample(rng, a.p_nominal)
    if seed in done:
        continue
    if new >= a.max_new:
        print("max-new reached", flush=True)
        os._exit(0)
    new += 1
    cfg, env = get_env(shape, th)
    cfg.perturb = pert
    env.reseed(seed)
    obs = env.reset()
    ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
    fsm = make_fsm(ctx, cfg.control.strategy)
    steps = 0
    while steps < a.max_steps:
        act = fsm.step()
        if act is None:
            break
        obs, *_ = env.step(act)
        ctx.obs = obs
        steps += 1
    ok = bool(env._check_success())
    log = getattr(fsm, "log", [])
    row = dict(seed=seed, shape=shape, thickness_mm=th, families=fams, cond=a.cond, success=ok, result=fsm.result, steps=steps,
               n_corrections=sum(1 for l in log if l["action"] not in ("abort_unrecoverable", "budget_exhausted")), log=log)
    with open(path, "a") as f:
        f.write(json.dumps(row) + "\n")
    print(f"{a.split}/{a.cond} {len(done) + new}/{a.n} seed {seed} {shape} {th}mm {','.join(fams) or 'nominal':26s} "
          f"{'OK  ' if ok else 'FAIL'} {fsm.result:24s} corr={row['n_corrections']} steps={steps}", flush=True)
for _, env in envs.values():
    env.close()
print("done", flush=True)

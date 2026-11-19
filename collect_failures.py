#!/usr/bin/env python
"""Faz 4: hata veri seti. Duzeltme KAPALI (Faz 6'daki hata-tespitine dayali duzeltme yok), kontrol bilerek bozulur
(thinobj/data/perturb.py), her adim kaydedilir (X: model girdisi, G: yalniz etiket) ve etiketler otomatik uretilir.

  python collect_failures.py --split train --n 200 --seed0 100000 --shard a
Bolmeler (nesne ve tohum ayrimi):
  train / val / test_seen : kalinlik {2,5,10} mm x {kutu,disk}, boyut carpani 0.85-1.15; tohum araliklari ayrik
  test_unseen             : GORULMEMIS nesneler: kalinlik {3,7} mm, boyut carpani 1.20-1.35
Cikti: data/failure/<split>_<shard>.npz  (X, G, ep_start, meta[json])
"""
import argparse
import json
import os
import time
from dataclasses import asdict

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
p = argparse.ArgumentParser()
p.add_argument("--split", required=True, choices=["train", "val", "test_seen", "test_unseen"])
p.add_argument("--n", type=int, default=100)
p.add_argument("--seed0", type=int, required=True)
p.add_argument("--shard", default="a")
p.add_argument("--p-nominal", type=float, default=0.25)
p.add_argument("--perception", default="noisy_depth", choices=["oracle", "noisy_depth", "sgbm", "ffs"], help="sgbm/ffs: stereo matching (mask from the simulator)")
p.add_argument("--max-steps", type=int, default=1500)
p.add_argument("--max-new", type=int, default=30,
               help="exit after this many NEW episodes (process memory grows ~100 MB/episode; the caller restarts and resumes)")
p.add_argument("--out", default="data/failure")
a = p.parse_args()

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx, StrategyFSM
from thinobj.data.labels import TYPES, label_episode
from thinobj.data.perturb import sample
from thinobj.data.signals import G_NAMES, X_NAMES, StepRecorder
from thinobj.env.pools import override
from thinobj.experiments.runner import make_env

UNSEEN = a.split == "test_unseen"
THICK = [3, 7] if UNSEEN else [2, 5, 10]
envs = {}
part_dir = f"{a.out}/parts/{a.split}_{a.shard}"      # per-episode checkpoints: a restart resumes from here
os.makedirs(part_dir, exist_ok=True)


def get_env(shape, th):
    k = (shape, th)
    if k not in envs:
        ov = [f"env.thin.thickness_mm={th}", f"env.thin.shape={shape}", "control.overhang_mode=adaptive",
              *(["ablation.perception=" + a.perception] if a.perception in ("oracle", "noisy_depth") else ["ablation.perception=stereo", f"perception.stereo_method={a.perception}"]),
              "ablation.recovery_on=false",
              *override("unseen_all" if UNSEEN else "seen")]      # box objects: held-out FlatLab assets only in test_unseen
        if UNSEEN:
            ov.append("env.thin.size_scale_range=[1.2,1.35]")
        cfg = load_config("configs/oracle.yaml", ov)
        envs[k] = (cfg, make_env(cfg), None)
    return envs[k]


t0 = time.time()
new = 0
for e in range(a.n):
    seed = a.seed0 + e
    part = f"{part_dir}/{seed}.npz"
    if os.path.exists(part):
        continue
    if new >= a.max_new:
        print(f"max-new {a.max_new} reached, exiting to free memory (rerun to resume)", flush=True)
        os._exit(0)
    new += 1
    rng = np.random.default_rng([a.seed0, e])        # per-episode rng -> deterministic regardless of resume
    shape = str(rng.choice(["box", "disk"]))
    th = int(rng.choice(THICK))
    cfg, env, _ = get_env(shape, th)
    pert, fams = sample(rng, a.p_nominal)
    cfg.perturb = pert
    env.reseed(seed)
    obs = env.reset()
    ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
    fsm = StrategyFSM(ctx, cfg.control.strategy)
    rec = StepRecorder(env, cfg)
    xs, gs = [], []
    while len(xs) < a.max_steps:
        ph = fsm.idx
        act = fsm.step()
        if act is None:
            break
        obs, *_ = env.step(act)
        ctx.obs = obs
        x, g = rec.record(obs, act, ph, ctx._state, ctx.fresh)
        xs.append(x); gs.append(g)
    X, G = np.array(xs), np.array(gs)
    success = bool(env._check_success())
    lab = label_episode(X, G, success, shape)
    m = (dict(seed=seed, shape=shape, thickness_mm=th, split=a.split, families=fams,
                     perturb={k: v for k, v in asdict(pert).items()}, fsm_result=fsm.result, success=success,
                     label=lab["label"], onset=lab["onset"], steps=len(X), feats=lab["feats"],
                     size_scale_unseen=UNSEEN, asset=env.obj_info.get("asset", "")))
    np.savez_compressed(part + ".tmp.npz", X=X, G=G, meta=json.dumps(m))
    os.replace(part + ".tmp.npz", part)               # atomic: a partial write never counts as done
    print(f"{a.split}/{a.shard} {e + 1}/{a.n} seed {seed} {shape} {th}mm {','.join(fams) or 'nominal':28s} "
          f"-> {fsm.result:26s} label={lab['label']}@{lab['onset']}  ({time.time() - t0:.0f}s)", flush=True)
for _, env, _ in envs.values():
    env.close()
Xs, Gs, starts, meta = [], [], [], []
for e in range(a.n):
    z = np.load(f"{part_dir}/{a.seed0 + e}.npz")
    starts.append(sum(len(x) for x in Xs))
    Xs.append(z["X"]); Gs.append(z["G"]); meta.append(json.loads(str(z["meta"])))
os.makedirs(a.out, exist_ok=True)
path = f"{a.out}/{a.split}_{a.shard}.npz"
np.savez_compressed(path, X=np.concatenate(Xs), G=np.concatenate(Gs), ep_start=np.array(starts),
                    meta=json.dumps(meta), x_names=json.dumps(X_NAMES), g_names=json.dumps(G_NAMES),
                    types=json.dumps(TYPES))
print("saved:", path)

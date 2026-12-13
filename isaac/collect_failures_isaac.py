#!/usr/bin/env python
"""Roadmap I4 item 3: failure dataset in Isaac Sim, the protocol of collect_failures.py (MuJoCo, docs/faz4_notlar.md).

Recovery OFF, execution deliberately perturbed (thinobj/data/perturb.py families), every control step recorded
(X: monitor input, the 32 columns of thinobj/data/signals.py X_NAMES; G: label-only ground truth, G_NAMES), labels produced
automatically by thinobj/data/labels.py. The controller is the Isaac I4 system (isaac/closed_loop.py, condition no_recovery:
SGBM push-look-verify), on the flat FlatLab pools.

  python isaac/collect_failures_isaac.py --split train --n 400 --seed0 100000 --shard a
Splits (same seeds as MuJoCo): train/val/test_seen: thickness {2,5,10} mm; test_unseen: {3,7} mm (unseen thicknesses only:
the flat pools have no held-out assets). Shape: box (seen_flat) or disk (disk_flat), 50/50.
Output: <out>/parts/<split>_<shard>/<seed>.npz per episode (resumable), then <out>/<split>_<shard>.npz (X, G, ep_start, meta).

Isaac stand-ins for the G columns: f_pad1/f_pad2 = left/right finger link - object normal force; f_other = every other robot
link - object (during the push phase the closed fingers ARE the pusher, so they count as f_other there, as the MuJoCo finger
bodies' non-pad geoms did); f_obj_table is not measured (0, not used by the labels).
"""
import argparse
import json
import os
import sys
import time
from dataclasses import asdict

p = argparse.ArgumentParser()
p.add_argument("--split", required=True, choices=["train", "val", "test_seen", "test_unseen"])
p.add_argument("--n", type=int, default=100)
p.add_argument("--seed0", type=int, required=True)
p.add_argument("--shard", default="a")
p.add_argument("--p-nominal", type=float, default=0.25)
p.add_argument("--max-steps", type=int, default=2400)
p.add_argument("--dome", type=float, default=500.0)
p.add_argument("--footprint", default="topray")
p.add_argument("--out", default="data/failure_isaac_v2")
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


from mon_tool import install_signals_stub  # noqa: E402

install_signals_stub()
from thinobj.data.labels import TYPES, label_episode  # noqa: E402
from thinobj.data.perturb import sample  # noqa: E402
from thinobj.data.signals import G_NAMES, X_NAMES  # noqa: E402

from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

import skill_c as C  # noqa: E402
from closed_loop import make_cl, raw_x, run_episode  # noqa: E402
from perception import StereoRig, StereoSetup, texture_table  # noqa: E402
from run_pools import POOLS  # noqa: E402

UNSEEN = a.split == "test_unseen"
THICK = [3, 7] if UNSEEN else [2, 5, 10]
SHAPES = {"box": "seen_flat", "disk": "disk_flat"}
part_dir = f"{a.out}/parts/{a.split}_{a.shard}"
os.makedirs(part_dir, exist_ok=True)

cfg = C.Cfg(object_pool=POOLS["seen_flat"])
env = C.ThinEdgeEnv(cfg)
env.reset(a.seed0)
texture_table(env)
rig = StereoRig(env, StereoSetup(dome=a.dome, footprint=a.footprint))
for _ in range(60):
    env.world.render()
cl = make_cl("no_recovery", perception="sgbm")

links = [str(pth).rsplit("/", 1)[-1] for pth in env.contacts.prim_paths]
LF, RF = links.index("panda_leftfinger"), links.index("panda_rightfinger")
print(f"[col] {a.split}/{a.shard} n {a.n} seed0 {a.seed0} contact links {links}", flush=True)


def g_row(fsm):
    s = env.object_state()
    m = env.contacts.get_contact_force_matrix(dt=1.0 / env.cfg.physics_hz)
    fo = np.zeros(len(links)) if m is None else np.linalg.norm(np.asarray(m)[:, 1, :], axis=-1)     # per link, object column
    f1, f2 = float(fo[LF]), float(fo[RF])
    other = float(fo.sum() - (0.0 if fsm.idx == 0 else f1 + f2))
    tcp = env.tcp()[0]
    rel = s.pos - tcp
    return [s.pos[0], s.pos[1], s.pos[2], s.yaw, env.object_height(), f1, f2, other, 0.0, rel[0], rel[1], rel[2],
            float(s.pos[1] > s.edge_y)]


t0 = time.time()
for e in range(a.n):
    seed = a.seed0 + e
    part = f"{part_dir}/{seed}.npz"
    if os.path.exists(part):
        continue
    rng = np.random.default_rng([a.seed0, e])        # per-episode rng: deterministic regardless of resume
    shape = str(rng.choice(["box", "disk"]))
    th = int(rng.choice(THICK))
    pert, fams = sample(rng, a.p_nominal)
    env.cfg.object_pool, env.cfg.thickness_mm = POOLS[SHAPES[shape]], float(th)
    env.cfg.perturb = C.Perturb(**asdict(pert))
    xs, gs = [], []

    def on_step(fsm):
        if len(xs) < a.max_steps:
            xs.append(raw_x(fsm))
            gs.append(np.asarray(g_row(fsm), np.float32))

    w0 = time.time()
    r = run_episode(env, rig, cl, seed, max_steps=a.max_steps, on_step=on_step)
    env.cfg.perturb = C.Perturb()
    X, G = np.array(xs, np.float32), np.array(gs, np.float32)
    lab = label_episode(X, G, r["success"], shape) if len(X) else dict(label="other", onset=-1, feats={})
    m = dict(seed=seed, shape=shape, thickness_mm=th, split=a.split, families=fams, perturb=asdict(pert),
             fsm_result=r["result"], success=r["success"], label=lab["label"], onset=lab["onset"], steps=len(X),
             feats=lab["feats"], asset=r.get("asset", ""), push_log=r["push_log"], wall_s=time.time() - w0)
    np.savez_compressed(part + ".tmp.npz", X=X, G=G, meta=json.dumps(m, default=float))
    os.replace(part + ".tmp.npz", part)
    print(f"[col] {a.split}/{a.shard} {e + 1}/{a.n} seed {seed} {shape} {th}mm {r.get('asset', '')[:22]:22s} "
          f"{','.join(fams) or 'nominal':28s} -> {r['result']:26s} label={lab['label']}@{lab['onset']} "
          f"({time.time() - w0:.0f}s, total {time.time() - t0:.0f}s)", flush=True)

Xs, Gs, starts, meta = [], [], [], []
for e in range(a.n):
    z = np.load(f"{part_dir}/{a.seed0 + e}.npz")
    starts.append(sum(len(x) for x in Xs))
    Xs.append(z["X"]); Gs.append(z["G"]); meta.append(json.loads(str(z["meta"])))
path = f"{a.out}/{a.split}_{a.shard}.npz"
np.savez_compressed(path, X=np.concatenate(Xs), G=np.concatenate(Gs), ep_start=np.array(starts), meta=json.dumps(meta),
                    x_names=json.dumps(X_NAMES), g_names=json.dumps(G_NAMES), types=json.dumps(TYPES))
print("[col] saved:", path, flush=True)
app.close()

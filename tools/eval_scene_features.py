#!/usr/bin/env python
"""Phase 9.2: perceived scene features vs the simulator's, per skill scene and perception source.
PYTHONPATH=. python tools/eval_scene_features.py --source sgbm --n 30 -> results/faz9/perception/<source>.jsonl (resumable) + summary."""
import argparse
import json
import os

os.environ.setdefault("MUJOCO_GL", "egl")
from pathlib import Path

import numpy as np

from thinobj.config import load_config
from thinobj.env.scenarios import SKILL_SCENES, scene_override
from thinobj.experiments.runner import make_env
from thinobj.perception.depth import DepthCfg, PerceptionError, perceive_depth
from thinobj.perception.scene import scene_features
from thinobj.skills.base import depth_cfg, features_from_state, sim_features

p = argparse.ArgumentParser()
p.add_argument("--source", default="sgbm", choices=["noisy", "sgbm", "ffs"])
p.add_argument("--scenes", nargs="+", default=list(SKILL_SCENES))
p.add_argument("--n", type=int, default=30)
p.add_argument("--seed0", type=int, default=920000)
p.add_argument("--out", default="results/faz9/perception")
a = p.parse_args()
os.makedirs(a.out, exist_ok=True)
path = Path(a.out) / f"{a.source}.jsonl"
done = set()
if path.exists():
    done = {(r["scene"], r["shape"], r["thickness_mm"], r["seed"]) for r in map(json.loads, path.read_text().splitlines())}

SHAPES = {"flat_table": ["box", "disk"], "pen_table": ["pen"], "plate_table": ["plate"], "pen_holder": ["pen"], "card_drawer": ["box"]}


def yaw_err(f, g):
    """Orientation error (deg) modulo the object's symmetry: pen / box pi, disk / plate none."""
    if g.shape in ("disk", "plate"):
        return None
    d = (f.yaw - g.yaw + np.pi / 2) % np.pi - np.pi / 2
    if g.shape == "box":                      # a box is also symmetric under 90 deg when sides are swapped (minAreaRect convention)
        d = min(abs(d), abs(abs(d) - np.pi / 2))
    return float(np.degrees(abs(d)))


def axis_err(f, g):
    """Angle (deg) between the perceived and true pen axes, sign-free."""
    if g.shape != "pen":
        return None
    ga = np.array(g.extra["axis"])
    if "axis" in f.extra:
        fa = np.array(f.extra["axis"])
    elif "axis_yaw" in f.extra:
        fa = np.array([np.cos(f.extra["axis_yaw"]), np.sin(f.extra["axis_yaw"]), 0.0])
    else:
        return None
    return float(np.degrees(np.arccos(np.clip(abs(fa @ ga) / np.linalg.norm(fa) / np.linalg.norm(ga), 0, 1))))


def pos_err(f, g):
    if g.pose == "upright":                   # in the holder: the holder centre
        fc, gc = f.extra.get("holder", {}).get("center"), g.extra["holder"]["center"]
        return None if fc is None else float(1e3 * np.hypot(fc[0] - gc[0], fc[1] - gc[1]))
    return float(1e3 * np.hypot(f.pos[0] - g.pos[0], f.pos[1] - g.pos[1]))


for sc in a.scenes:
    for shape in SHAPES[sc]:
        for th in SKILL_SCENES[sc][2]:
            cfg = load_config("configs/final.yaml", scene_override(sc) + [f"env.thin.shape={shape}", f"env.thin.thickness_mm={th}",
                                                                          "ablation.perception=stereo" if a.source != "noisy" else
                                                                          "ablation.perception=noisy_depth",
                                                                          f"perception.stereo_method={a.source if a.source != 'noisy' else 'sgbm'}"])
            env = None
            for e in range(a.n):
                seed = a.seed0 + e
                if (sc, shape, th, seed) in done:
                    continue
                env = env or make_env(cfg)
                env.reseed(seed)
                env.reset()
                g = sim_features(env)
                row = dict(scene=sc, shape=shape, thickness_mm=th, seed=seed, source=a.source, truth=g.to_dict())
                try:
                    f = scene_features(env, depth_cfg(cfg), np.random.default_rng([seed, 9]), a.source)
                    row.update(ok=True, perceived=f.to_dict(), yaw_err_deg=None if g.pose == "upright" else yaw_err(f, g),
                               axis_err_deg=axis_err(f, g), pos_err_mm=pos_err(f, g), camera=f.extra.get("camera"),
                               h_e_err_mm=float(1e3 * (f.h_e - g.h_e)), L_err_mm=None if g.pose == "upright" else float(1e3 * (f.L - g.L)),
                               class_ok=bool(f.shape == g.shape and f.cross_section == g.cross_section and f.pose == g.pose),
                               blocked_ok=bool(bool(f.edge_blocked) == bool(g.edge_blocked)))
                except PerceptionError as ex:
                    row.update(ok=False, error=str(ex))
                if g.shape in ("box", "disk") and not env.thin.stereo_top:
                    # the Phase 3-8 pipeline (perceive_depth) on the same scene, for the flat objects it was built for
                    try:
                        o = features_from_state(perceive_depth(env, depth_cfg(cfg), np.random.default_rng([seed, 9])))
                        row.update(old_ok=True, old_yaw_err_deg=yaw_err(o, g), old_pos_err_mm=pos_err(o, g),
                                   old_h_e_err_mm=float(1e3 * (o.h_e - g.h_e)), old_L_err_mm=float(1e3 * (o.L - g.L)),
                                   old_class_ok=bool(o.shape == g.shape))
                    except PerceptionError as ex:
                        row.update(old_ok=False, old_error=str(ex))
                with open(path, "a") as fh:
                    fh.write(json.dumps(row, default=float) + "\n")
                print(sc, shape, th, seed, "ok" if row["ok"] else "ERR", {k: (round(v, 2) if isinstance(v, float) else v)
                      for k, v in row.items() if k.endswith(("_err_mm", "_deg", "_ok"))}, flush=True)
            if env is not None:
                env.close()
print("done", flush=True)

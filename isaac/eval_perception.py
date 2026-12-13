#!/usr/bin/env python
"""Roadmap I3: stereo perception accuracy on FlatLab objects (scene right after reset, as at the start of skill C).

Per episode: thickness error, shape (box / disk) correct, centre xy error, size error, against the simulator state.
Sources: sgbm (stereo) and depth (rendered depth: the estimation step alone).

  python isaac/eval_perception.py --n 20
  python isaac/eval_perception.py --n 2 --save_images results/isaac/i3/images
"""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=20)
p.add_argument("--seed0", type=int, default=0)
p.add_argument("--thickness", type=float, nargs="*", default=[2, 3, 5, 7, 10])
p.add_argument("--pools", nargs="*", default=["seen", "disk"])
p.add_argument("--out", default="results/isaac/i3/perception.json")
p.add_argument("--save_images", default="")
p.add_argument("--block", type=int, default=3)
p.add_argument("--mode", default="hh")
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

from perception import PerceptionError, StereoRig, StereoSetup, perceive, texture_table  # noqa: E402
from skill_c import Cfg, ThinEdgeEnv  # noqa: E402

POOLS = {"seen": tuple([f"Book/Book{i}" for i in range(1, 5)] + [f"Magazine/Magazine{i}" for i in range(1, 6)]
                       + [f"Photo_Album/Photo_Album{i}" for i in range(1, 4)]),
         "disk": tuple(f"Disk/Disk{i}" for i in range(1, 7))}

env = ThinEdgeEnv(Cfg(object_pool=POOLS[a.pools[0]]))
env.reset(a.seed0)
texture_table(env)
rig = StereoRig(env, StereoSetup(block=a.block, mode=a.mode))
print(f'[i3] SGBM block {a.block} mode {a.mode}', flush=True)
for _ in range(60):                                   # stream in materials / textures before measuring
    env.world.render()
rows, t0 = [], time.time()
for pool in a.pools:
    for t in a.thickness:
        env.cfg.object_pool, env.cfg.thickness_mm = POOLS[pool], float(t)
        for i in range(a.n):
            seed = a.seed0 + i
            env.reset(seed)
            gt = env.object_state()
            row = dict(pool=pool, asset=env.obj_info["asset"], shape=gt.shape, thickness_mm=t, seed=seed)
            for src in ("sgbm", "depth"):
                rng = np.random.default_rng(seed)
                try:
                    est = perceive(rig, rng, source=src)
                    gsize = sorted(gt.size)
                    esize = sorted(est.size)
                    row[src] = dict(ok=True, thick_err_mm=1000 * (est.thickness - gt.thickness), shape=est.shape,
                                    shape_ok=est.shape == gt.shape, xy_err_mm=1000 * float(np.linalg.norm(est.pos[:2] - gt.pos[:2])),
                                    size_err_mm=1000 * float(np.abs(np.array(esize[:len(gsize)]) - np.array(gsize[:len(esize)])).max()),
                                    valid_frac=est.extra["valid_px"] / max(est.extra["mask_px"], 1), fill=est.extra["fill"])
                except PerceptionError as e:
                    row[src] = dict(ok=False, error=str(e))
            rows.append(row)
            sg = row["sgbm"]
            print(f"[i3] {row['asset']:24s} {t:g} mm seed {seed}: " + (
                f"SGBM thick {sg['thick_err_mm']:+.2f} mm, shape {sg['shape']}{'' if sg['shape_ok'] else ' WRONG'}, xy {sg['xy_err_mm']:.1f} mm, "
                f"size {sg['size_err_mm']:.1f} mm, valid {100 * sg['valid_frac']:.0f}% | depth thick {row['depth'].get('thick_err_mm', float('nan')):+.2f} mm"
                if sg["ok"] else f"SGBM FAILED: {sg['error']}"), flush=True)
            if a.save_images and i == 0:
                from PIL import Image
                os.makedirs(a.save_images, exist_ok=True)
                L, R, _, mask = rig.capture()
                ov = L.copy()
                ov[mask] = (0.5 * ov[mask] + [0, 127, 0]).astype(np.uint8)
                Image.fromarray(np.concatenate([L, R, ov], 1)).save(f"{a.save_images}/{pool}_{t:g}mm_seed{seed}.png")


def rmse(v):
    v = np.asarray(v, float)
    return float(np.sqrt(np.mean(v ** 2))) if len(v) else float("nan")


summary = []
print("[i3] SUMMARY (SGBM | rendered depth): thickness RMSE mm, shape accuracy, xy error mm (median), failures")
for pool in a.pools:
    for t in a.thickness:
        cell = [r for r in rows if r["pool"] == pool and r["thickness_mm"] == t]
        s_ok = [r["sgbm"] for r in cell if r["sgbm"]["ok"]]
        d_ok = [r["depth"] for r in cell if r["depth"]["ok"]]
        line = dict(pool=pool, thickness_mm=t, n=len(cell), sgbm_fail=len(cell) - len(s_ok),
                    sgbm_thick_rmse=rmse([x["thick_err_mm"] for x in s_ok]), sgbm_thick_bias=float(np.mean([x["thick_err_mm"] for x in s_ok])) if s_ok else float("nan"),
                    sgbm_shape_acc=float(np.mean([x["shape_ok"] for x in s_ok])) if s_ok else float("nan"),
                    sgbm_xy_med=float(np.median([x["xy_err_mm"] for x in s_ok])) if s_ok else float("nan"),
                    depth_thick_rmse=rmse([x["thick_err_mm"] for x in d_ok]),
                    depth_shape_acc=float(np.mean([x["shape_ok"] for x in d_ok])) if d_ok else float("nan"))
        summary.append(line)
        print(f"[i3]   {pool:5s} {t:4g} mm: thick RMSE {line['sgbm_thick_rmse']:.2f} (bias {line['sgbm_thick_bias']:+.2f}) | "
              f"{line['depth_thick_rmse']:.2f}, shape {line['sgbm_shape_acc']:.2f} | {line['depth_shape_acc']:.2f}, "
              f"xy {line['sgbm_xy_med']:.1f}, SGBM failures {line['sgbm_fail']}/{line['n']}", flush=True)
print(f"[i3] {len(rows)} scenes in {time.time() - t0:.0f} s", flush=True)
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
json.dump(dict(summary=summary, scenes=rows), open(a.out, "w"), indent=1, default=float)
print("[i3] saved", a.out, flush=True)
app.close()

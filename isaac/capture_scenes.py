#!/usr/bin/env python
"""Start images of the end-to-end scenes with the simulator's masks, for tests of a real segmentation front end (tools/vision_front_eval.py).
  python isaac/capture_scenes.py --family flat --pool rigid_all --n 1 --out results/isaac/vision/flat
Per scene <out>/<i>.npz: left, right (rgb), obj_l, obj_r, fix_l, table (masks); <out>/rows.jsonl: true class, asset, seed."""
import argparse
import json
import os

p = argparse.ArgumentParser()
p.add_argument("--family", required=True, choices=["flat", "plate", "pen", "cloth", "flatlab"], help="flatlab: large cloths, isaac/flatlab_bench.py")
p.add_argument("--pool", default="rigid_all")
p.add_argument("--objects", nargs="*", help="flatlab: these objects")
p.add_argument("--n", type=int, default=1)
p.add_argument("--seed0", type=int, default=970000)
p.add_argument("--spread", action="store_true", help="another seed for every object, as in isaac/run_e2e.py")
p.add_argument("--thickness", type=float, default=0, help="flat: mm; 0 = drawn from 2, 5, 10")
p.add_argument("--noise", default="", help="kinds of isaac/real_noise.py, comma separated")
p.add_argument("--scene", default="", choices=["", "wall", "closed", "far", "tray"], help="flat: isaac/edgeless.py")
p.add_argument("--wall-h", type=float, default=6, help="cm")
p.add_argument("--out", required=True)
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

import skills_ab as S  # noqa: E402
from perception import StereoRig, StereoSetup, texture_table  # noqa: E402
from run_pools import POOLS  # noqa: E402
from skill_c import Cfg  # noqa: E402
from vision_client import table_mask  # noqa: E402

cam = {}
if a.family == "flat":
    objects = list(POOLS[a.pool])
    Env = S.SkillEnv
    if a.scene:
        import edgeless
        edgeless.WALL_H = a.wall_h / 100
        Env = edgeless.make(Env, a.scene)
    env = Env(Cfg(object_pool=tuple(objects)), "flat")
elif a.family == "plate":
    S.PUSH_EDGE_GAP = (0.003, 0.050)
    objects = list(S.PLATE_OBJECTS)
    env = S.SkillEnv(Cfg(object_pool=tuple(objects)), "plate_push")
elif a.family == "pen":
    import skill_pen
    objects, cam = list(skill_pen.PEN_OBJECTS), skill_pen.TOP_CAM
    env = skill_pen.PenEnv(Cfg(object_pool=tuple(objects)))
elif a.family == "flatlab":
    import flatlab_bench
    objects = a.objects or list(flatlab_bench.BENCH_OBJECTS)
    env = flatlab_bench.BenchEnv(Cfg(object_pool=tuple(objects)))
else:
    import skill_cloth
    objects = list(skill_cloth.CLOTH_OBJECTS)
    env = skill_cloth.ClothEnv(Cfg(object_pool=tuple(objects)))
import e2e  # noqa: E402

env.reset(a.seed0, objects[0])
texture_table(env)
rig = StereoRig(env, StereoSetup(dome=500.0, footprint="topray", **cam))
noise = None
if a.noise:
    from real_noise import Noise
    noise = Noise(env, rig, a.noise.split(","))
e2e._right_masks(rig)
for _ in range(60):
    env.world.render()
os.makedirs(a.out, exist_ok=True)
rng, i = np.random.default_rng(a.seed0), 0
with open(os.path.join(a.out, "rows.jsonl"), "w") as f:
    for k in range(a.n):
        for obj in objects:
            if a.family == "flat":
                env.cfg.thickness_mm = a.thickness or float(rng.choice([2, 5, 10]))
            seed = a.seed0 + (k * len(objects) + objects.index(obj) if a.spread else k)
            env.reset(seed, obj)
            drawn = noise.draw(a.seed0 + k + 1000 * objects.index(obj)) if noise else None      # another draw for every object
            L, R, _, m = rig.capture()
            obj_r = e2e._right_masks(rig)
            obj_r = obj_r[0] if isinstance(obj_r, tuple) else obj_r
            fix = e2e._seg_masks(rig)[1]
            truth = {}
            if a.family == "pen":                               # vertices of the pen (world), for the error of the measured tip and axis
                X = np.asarray(env._pen_world()[0])
                truth = dict(pen=X[:: max(len(X) // 4000, 1)], rim=env.holder["height"], center=np.asarray(env.holder["center"]))
            np.savez_compressed(os.path.join(a.out, f"{i}.npz"), left=L, right=R, obj_l=m, obj_r=np.asarray(obj_r, bool), fix_l=fix, table=table_mask(rig, "left"), table_r=table_mask(rig, "right"), **truth)
            f.write(json.dumps(dict(i=i, family=a.family, asset=obj, seed=seed, scene=a.scene, wall_h=a.wall_h if a.scene in ("wall", "closed") else 0, thickness_mm=env.cfg.thickness_mm if a.family == "flat" else 0, noise=drawn)) + "\n")
            f.flush()
            i += 1
print("[cap] done", i, flush=True)
app.close()

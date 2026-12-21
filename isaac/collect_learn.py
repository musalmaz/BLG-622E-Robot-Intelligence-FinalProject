#!/usr/bin/env python
"""Data for the learned edge-pinch skill L (isaac/skill_learn.py): episodes on FlatLab objects in the C scene, thickness uniform in
--thick, push and pinch parameters from the exploration mixture (--policy random) or a trained model (--policy <model.pt>, with
--eps exploration). Per episode: a row in <out>/rows.jsonl and the observations in <out>/ep/<seed>.npz. Resumable.
  python isaac/collect_learn.py --pool learn_train --n 500 --seed0 1000000 --out results/isaac/learn/random_a
Exploration mixture (per decision): 40 % uniform, 30 % around C's parameters, 30 % around push_rim's (N(0, 0.15) in [0,1] units):
the two hand-written skills only seed the exploration; the chosen parameters come from the learned predictors."""
import argparse
import json
import os
import time

p = argparse.ArgumentParser()
p.add_argument("--pool", default="learn_train")
p.add_argument("--n", type=int, default=100)
p.add_argument("--seed0", type=int, default=1000000)
p.add_argument("--thick", type=float, nargs=2, default=[2.0, 12.0], help="thickness range (mm), uniform")
p.add_argument("--policy", default="random", help="random | path of a model from tools/train_learn.py")
p.add_argument("--eps", type=float, default=0.0, help="with a model: probability of an exploration-mixture decision")
p.add_argument("--out", required=True)
p.add_argument("--video", default="", help="mp4 path, {obj} {t} {seed} replaced")
p.add_argument("--max-videos", type=int, default=3)
p.add_argument("--match", nargs="*", default=[], help="pools: episodes as isaac/run_closed_loop.py (pool x --thick-list x n seeds, "
               "object and pose from env.reset(seed) on the pool) for paired comparisons")
p.add_argument("--thick-list", type=float, nargs="*", default=[2, 3, 5, 7, 10])
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

import skill_learn as L  # noqa: E402
import skills_ab as S  # noqa: E402
from perception import StereoRig, StereoSetup, texture_table  # noqa: E402
from run_pools import POOLS  # noqa: E402
from skill_c import Cfg  # noqa: E402

from learn_policy import PRIOR_G, PRIOR_P, explore  # noqa: E402  (the behaviour distribution lives with the policy)


objects = list(POOLS[a.pool]) if not a.match else sorted({o for q in a.match for o in POOLS[q]})
cfg = Cfg(object_pool=tuple(objects))
env = S.SkillEnv(cfg, "flat")
env.reset(a.seed0, objects[0])
texture_table(env)
rig = StereoRig(env, StereoSetup(dome=500.0, footprint="topray"))
for _ in range(60):
    env.world.render()

policy = None
if a.policy != "random":
    import learn_policy
    policy = learn_policy.Policy(a.policy)

on_step, writer = None, {}
if a.video:
    import subprocess

    import omni.replicator.core as rep
    import omni.usd
    from pxr import Gf, UsdGeom
    W, H = 960, 540
    stage = omni.usd.get_context().get_stage()
    vc = UsdGeom.Camera.Define(stage, "/World/VideoCam")
    vc.CreateFocalLengthAttr(18.0)
    vc.CreateClippingRangeAttr(Gf.Vec2f(0.01, 100.0))
    view = Gf.Matrix4d().SetLookAt(Gf.Vec3d(1.0, 1.05, 1.45), Gf.Vec3d(0.0, 0.30, 0.85), Gf.Vec3d(0, 0, 1))
    UsdGeom.Xformable(vc).AddTransformOp().Set(view.GetInverse())
    rgb = rep.AnnotatorRegistry.get_annotator("rgb")
    rgb.attach([rep.create.render_product("/World/VideoCam", (W, H))])
    for _ in range(120):
        env.world.render()

    def on_step(_x):
        if "p" not in writer:
            return
        img = rgb.get_data()
        if img is not None and getattr(img, "size", 0):
            writer["p"].stdin.write(np.ascontiguousarray(img[..., :3]).tobytes())

os.makedirs(os.path.join(a.out, "ep"), exist_ok=True)
path = os.path.join(a.out, "rows.jsonl")
done = set()
if os.path.exists(path):
    done = {(r.get("pool"), r["thickness_mm"] if a.match else None, r["seed"]) for r in map(json.loads, filter(str.strip, open(path)))}
print(f"[learn] pool {a.match or a.pool} ({len(objects)} objects) policy {a.policy} eps {a.eps} n {a.n} done {len(done)}", flush=True)
if a.match:
    plan = [(q, float(t), a.seed0 + i) for q in a.match for t in a.thick_list for i in range(a.n)]
else:
    plan = [(a.pool, None, a.seed0 + i) for i in range(a.n)]
t0, nv, k = time.time(), 0, 0
for pool, t_fix, seed in plan:
    if (pool, t_fix, seed) in done:
        continue
    rng = np.random.default_rng(seed)
    if a.match:
        env.cfg.object_pool, env.cfg.thickness_mm = tuple(POOLS[pool]), t_fix
        env.reset(seed)
        obj = env.obj_info["asset"]
    else:
        obj = objects[int(rng.integers(len(objects)))]
        env.cfg.thickness_mm = float(rng.uniform(*a.thick))
        env.reset(seed, obj)
    w0 = time.time()
    rec = bool(a.video) and nv < a.max_videos
    if rec:
        env.render = True
        vpath = a.video.format(obj=obj.split("/")[-1], t=f"{env.cfg.thickness_mm:.0f}", seed=seed)
        os.makedirs(os.path.dirname(vpath) or ".", exist_ok=True)
        writer["p"] = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                        "-r", "20", "-i", "-", "-pix_fmt", "yuv420p", "-vcodec", "libx264", vpath], stdin=subprocess.PIPE)
    src = {}

    def fp(o):
        if policy and rng.random() >= a.eps:
            src["push"] = "model"
            return policy.push(o, rng)
        src["push"] = "explore"
        return explore(rng, PRIOR_P, L.N_P)

    def fg(o):
        if policy and rng.random() >= a.eps:
            src["pinch"] = "model"
            return policy.pinch(o, rng)
        src["pinch"] = "explore"
        return explore(rng, PRIOR_G, L.N_G)

    record = {}
    try:
        r = L.run_episode(env, rig, seed, fp, fg, on_step=on_step if rec else None, record=record)
    except Exception as e:                      # scored as failure; the data row keeps the error
        import traceback
        traceback.print_exc()
        r = dict(seed=seed, **env.obj_info, success=False, result=f"fail:error:{type(e).__name__}", stage="error")
    if rec:
        writer.pop("p").stdin.close()
        env.render = False
        nv += 1
    if policy:
        r["q"] = dict(policy.last)
        policy.last.clear()
    r.update(thickness_mm=env.cfg.thickness_mm, src=src, wall_s=time.time() - w0, pool=pool, policy=a.policy)
    ep = {}
    for key in ("obs0", "obs1"):
        if key in record:
            for s_ in ("sgbm", "depth"):
                ep[f"{key}_{s_}_maps"] = record[key][s_]["maps"]
                ep[f"{key}_{s_}_scal"] = record[key][s_]["scal"]
    for key in ("a_push", "a_pinch"):
        if key in record:
            ep[key] = record[key]
    np.savez_compressed(os.path.join(a.out, "ep", f"{seed}.npz"), **ep)
    with open(path, "a") as f:
        f.write(json.dumps(r, default=float) + "\n")
    k += 1
    print(f"[learn] {obj:28s} {env.cfg.thickness_mm:4.1f} mm seed {seed}: {'OK  ' if r['success'] else 'FAIL'} {r['result']:26s} "
          f"stage {r.get('stage')} push_ok {r.get('push_ok')} over {r.get('over_log')} src {src} {r['wall_s']:.1f}s", flush=True)
rows = [json.loads(l) for l in open(path) if l.strip()]
print(f"[learn] SUMMARY {sum(r['success'] for r in rows)}/{len(rows)} success, push_ok {sum(bool(r.get('push_ok')) for r in rows)}, "
      f"this run {k} in {time.time() - t0:.0f} s", flush=True)
app.close()

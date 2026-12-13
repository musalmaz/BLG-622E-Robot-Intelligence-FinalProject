#!/usr/bin/env python
"""Roadmap I1 scene checks (docs/isaac_yol_haritasi.md), no robot motion (the arm holds its home pose):
  rest:     the object is placed on the table and must lie still for 2 s (no jitter, no drift).
  overhang: the object is placed with its tip past the free edge by the push goal (grip_20: min(20 mm, centre-to-tip - 2 mm)),
            the centre of mass stays on the table; it must not tip over or slide off in 2 s.

  python isaac/check_scene.py --n 5
"""
import argparse
import json
import os

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=5)
p.add_argument("--out", default="results/isaac/i1_scene_check.json")
a = p.parse_args()
os.environ.setdefault("OMNI_KIT_ACCEPT_EULA", "YES")
from isaacsim import SimulationApp  # noqa: E402

app = SimulationApp({"headless": True})
import numpy as np  # noqa: E402

from skill_c import Cfg, ThinEdgeEnv  # noqa: E402

env = ThinEdgeEnv(Cfg())
rows = []


def watch(seconds):
    """Hold the arm still, return (max speed after 0.25 s, xy drift, z change, tilt deg) of the object."""
    tcp, R, _ = env.tcp()
    p0 = env.objp.get_world_poses()[0].numpy()[0].copy()
    vmax, n = 0.0, int(seconds * env.cfg.control_hz)
    for i in range(n):
        env.step(tcp, R, -1.0)
        if i >= env.cfg.control_hz // 4:
            v = env.objp.get_velocities()[0].numpy()[0]
            vmax = max(vmax, float(np.linalg.norm(v)))
    p1, q1 = (x.numpy()[0] for x in env.objp.get_world_poses())
    tilt = float(np.degrees(2 * np.arccos(np.clip(np.hypot(q1[0], q1[3]), -1, 1))))
    return vmax, float(np.linalg.norm(p1[:2] - p0[:2])), float(p1[2] - p0[2]), tilt


SEEN = tuple([f"Book/Book{i}" for i in range(1, 5)] + [f"Magazine/Magazine{i}" for i in range(1, 6)]
             + [f"Photo_Album/Photo_Album{i}" for i in range(1, 4)])
DISK = tuple(f"Disk/Disk{i}" for i in range(1, 7))
for shape, pool in (("box", SEEN), ("disk", DISK)):          # FlatLab objects only
    for t in (2, 3, 5, 7, 10):
        env.cfg.object_pool, env.cfg.thickness_mm = pool, float(t)
        for seed in range(a.n):
            env.reset(seed)
            rest = watch(2.0)
            # overhang placement: tip past the edge by the push goal, along the current yaw
            s = env.object_state()
            goal = min(env.cfg.overhang_grip, s.back_extent() - env.cfg.overhang_max_com)
            _, depth = s.best_pinch()
            dy = goal - depth
            pos, quat = (x.numpy() for x in env.objp.get_world_poses())
            pos[0, 1] += dy
            env.objp.set_world_poses(positions=pos, orientations=quat)
            env.objp.set_velocities(np.zeros((1, 3)), np.zeros((1, 3)))
            _, depth_set = env.object_state().best_pinch()
            over = watch(2.0)
            fell = over[2] < -0.002 or over[3] > 5.0
            r = dict(shape=shape, asset=env.obj_info["asset"], thickness_mm=t, seed=seed, rest_vmax=rest[0], rest_drift=rest[1], rest_dz=rest[2],
                     rest_tilt=rest[3], overhang_set=depth_set, over_vmax=over[0], over_drift=over[1], over_dz=over[2],
                     over_tilt=over[3], fell=bool(fell))
            rows.append(r)
            print(f"[i1] {env.obj_info['asset']} {t} mm seed {seed}: rest vmax {rest[0] * 1000:.2f} mm/s drift {rest[1] * 1000:.2f} mm "
                  f"dz {rest[2] * 1000:+.2f} mm | overhang {depth_set * 1000:.1f} mm: vmax {over[0] * 1000:.2f} mm/s "
                  f"drift {over[1] * 1000:.2f} mm dz {over[2] * 1000:+.2f} mm tilt {over[3]:.2f} deg "
                  f"{'FELL' if fell else 'ok'}", flush=True)
os.makedirs(os.path.dirname(a.out), exist_ok=True)
json.dump(rows, open(a.out, "w"), indent=1)
print("[i1] SUMMARY rest: max vmax %.2f mm/s, max drift %.2f mm | overhang: fell %d/%d, max drift %.2f mm, max tilt %.2f deg" % (
    1000 * max(r["rest_vmax"] for r in rows), 1000 * max(r["rest_drift"] for r in rows), sum(r["fell"] for r in rows), len(rows),
    1000 * max(r["over_drift"] for r in rows), max(r["over_tilt"] for r in rows)), flush=True)
app.close()

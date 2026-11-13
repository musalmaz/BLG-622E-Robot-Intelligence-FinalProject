#!/usr/bin/env python
"""Faz 3: algi hatasini oracle'a gore olc (RQ1). Kalinlik, konum, boyut, yaw, ayak izi IoU.

  python eval_perception.py --n 20 --sigma 0.25
"""
import argparse
import json
import os

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
p = argparse.ArgumentParser()
p.add_argument("--thickness", type=float, nargs="*", default=[2, 5, 10])
p.add_argument("--shape", nargs="*", default=["box", "disk"])
p.add_argument("--n", type=int, default=20)
p.add_argument("--sigma", type=float, default=0.25, help="stereo disparite belirsizligi (px)")
p.add_argument("--dropout", type=float, default=0.0)
p.add_argument("--settle", type=int, default=20, help="olcumden once yerlesme adimi")
p.add_argument("--source", default="noisy", choices=["noisy", "sgbm", "ffs"])
p.add_argument("--erode", type=int, default=2)
p.add_argument("--block", type=int, default=3)
p.add_argument("--mode", default="3way")
p.add_argument("--set", nargs="*", default=[], help="ek ayar override'lari, ornek: env.thin.object_texture=false")
p.add_argument("--light", type=float, default=1.0, help="isik carpani (<1 karanlik)")
p.add_argument("--cam-noise", type=float, default=0.0, help="kamera gurultusu (8-bit seviye)")
p.add_argument("--glare", type=float, default=0.0)
p.add_argument("--blur", type=float, default=0.0)
p.add_argument("--mask", default="sim", choices=["sim", "rgb"], help="nesne maskesi: simulasyon | egitilmis U-Net")
p.add_argument("--noise-free", action="store_true")
p.add_argument("--out", default="results/faz3/algi.json")
a = p.parse_args()

import cv2
from thinobj.config import load_config
from thinobj.experiments.runner import make_env
from thinobj.perception.depth import DepthCfg, PerceptionError, perceive_depth
from thinobj.perception.state import oracle_state


def footprint_iou(s1, s2, res=0.0005):
    def poly(s):
        if s.shape == "disk":
            t = np.linspace(0, 2 * np.pi, 120)
            return np.c_[s.pos[0] + s.size[0] * np.cos(t), s.pos[1] + s.size[0] * np.sin(t)]
        hx, hy = s.size
        c, sn = np.cos(s.yaw), np.sin(s.yaw)
        q = np.array([[sx * hx, sy * hy] for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
        return q @ np.array([[c, sn], [-sn, c]]) + s.pos[:2]
    p1, p2 = poly(s1), poly(s2)
    lo = np.minimum(p1.min(0), p2.min(0)) - 0.005
    hi = np.maximum(p1.max(0), p2.max(0)) + 0.005
    W, H = ((hi - lo) / res).astype(int) + 1
    m = []
    for q in (p1, p2):
        im = np.zeros((H, W), np.uint8)
        cv2.fillPoly(im, [((q - lo) / res).astype(np.int32)], 1)
        m.append(im.astype(bool))
    return float((m[0] & m[1]).sum() / max((m[0] | m[1]).sum(), 1))


rows = []
c = DepthCfg(sigma_disp_px=a.sigma, dropout=a.dropout, source=a.source, erode_px=a.erode, stereo_block=a.block, stereo_mode=a.mode,
             light=a.light, cam_noise=a.cam_noise, glare=a.glare, blur_px=a.blur, mask_source=a.mask)
for th in a.thickness:
    for sh in a.shape:
        cfg = load_config("configs/oracle.yaml", [f"env.thin.thickness_mm={th}", f"env.thin.shape={sh}"] + a.set)
        env = make_env(cfg)
        errs, rejected = [], 0
        for seed in range(a.n):
            env.reseed(seed)
            env.reset()
            for _ in range(a.settle):
                env.step(np.zeros(env.action_dim))
            o = oracle_state(env)
            try:
                s = perceive_depth(env, c, np.random.default_rng(seed), noise=not a.noise_free)
            except PerceptionError:
                rejected += 1          # algi kendini guvenilmez ilan etti (kontrol son tahmini kullanir)
                continue
            errs.append(dict(seed=seed, d_thick_mm=(s.thickness - o.thickness) * 1e3,
                             d_pos_mm=float(np.linalg.norm(s.pos[:2] - o.pos[:2])) * 1e3,
                             d_edge_mm=(s.edge_distance - o.edge_distance) * 1e3,
                             iou=footprint_iou(s, o), shape_ok=s.shape == o.shape,
                             sigma_mm=s.sigma_thickness * 1e3))
        env.close()
        if not errs:
            print(f'{sh} {th} mm: {rejected}/{a.n} rejected, no measurement', flush=True)
            continue
        e = lambda k: np.array([r[k] for r in errs])
        row = dict(rejected=rejected, shape=sh, thickness_mm=th, n=a.n, sigma_px=a.sigma, source=a.source, mask=a.mask, scene=dict(light=a.light, cam_noise=a.cam_noise, glare=a.glare, blur=a.blur), overrides=a.set,
                   thick_bias_mm=float(e("d_thick_mm").mean()), thick_rmse_mm=float(np.sqrt((e("d_thick_mm") ** 2).mean())),
                   thick_max_abs_mm=float(np.abs(e("d_thick_mm")).max()),
                   pos_err_mm=float(e("d_pos_mm").mean()), edge_err_rmse_mm=float(np.sqrt((e("d_edge_mm") ** 2).mean())),
                   iou_mean=float(e("iou").mean()), shape_acc=float(e("shape_ok").mean()), sigma_est_mm=float(e("sigma_mm").mean()))
        rows.append(row)
        print(" ".join(f"{k}={v:.2f}" if isinstance(v, float) else f"{k}={v}" for k, v in row.items()), flush=True)
os.makedirs(os.path.dirname(a.out), exist_ok=True)
json.dump(rows, open(a.out, "w"), indent=1)

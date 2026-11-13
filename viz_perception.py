#!/usr/bin/env python
"""Faz 3: algiyi gorsellestir. Bir bolum calistirir ve her N adimda uc panel kaydeder:
  1) RGB (stereo_left) + ayak izi: YESIL = gercek (oracle), KIRMIZI = o anki ham algi, SARI = kontrolun kullandigi (izlenen) durum
  2) gurultulu derinlik (renk haritasi, masa duzlemine yakin aralik)
  3) nesne maskesi + sayisal hata (kalinlik, konum, gorunurluk)
Cikti: mp4 + kare PNG'leri (ekran gerekmez).

  python viz_perception.py --thickness 5 --shape box --seed 0
  python viz_perception.py --source ffs --no-object-texture --thickness 2   # stereo, dokusuz nesne
"""
import argparse
import os

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
p = argparse.ArgumentParser()
p.add_argument("--thickness", type=float, default=5)
p.add_argument("--shape", default="box")
p.add_argument("--seed", type=int, default=0)
p.add_argument("--every", type=int, default=4, help="kac adimda bir kare")
p.add_argument("--max-steps", type=int, default=1500)
p.add_argument("--sigma", type=float, default=0.25)
p.add_argument("--source", default="noisy", choices=["noisy", "sgbm", "ffs"],
               help="noisy: sim derinligi+gurultu | sgbm / ffs: sol-sag RGB cifti ile stereo (kontrol de bu algiyi kullanir)")
p.add_argument("--no-object-texture", action="store_true", help="nesne dokusuz (stereo icin zor durum)")
p.add_argument("--out", default="results/faz3/viz")
p.add_argument("overrides", nargs="*")
a = p.parse_args()

import cv2

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx, StrategyFSM
from thinobj.experiments.runner import make_env
from thinobj.perception.depth import (DepthCfg, PerceptionError, _renderer, camera_pose, perceive_depth,
                                      render_rgbd)
from thinobj.perception.state import oracle_state

PW, PH = 480, 360          # panel boyutu
cfg = load_config("configs/oracle.yaml", [f"env.thin.thickness_mm={a.thickness}", f"env.thin.shape={a.shape}",
                                          "control.overhang_mode=adaptive", f"perception.sigma_disp_px={a.sigma}"]
                  + (["ablation.perception=noisy_depth"] if a.source == "noisy"
                     else ["ablation.perception=stereo", f"perception.stereo_method={a.source}"])
                  + (["env.thin.object_texture=false"] if a.no_object_texture else []) + a.overrides)
env = make_env(cfg)
env.reseed(a.seed)
obs = env.reset()
arm = ArmController(env, cfg)
ctx = Ctx(env, cfg, arm, obs, seed=a.seed)
fsm = StrategyFSM(ctx, cfg.control.strategy)
dc = DepthCfg(width=cfg.perception.width, height=cfg.perception.height, sigma_disp_px=a.sigma, source=a.source)
rng = np.random.default_rng(a.seed + 1000)


def footprint(s, z):
    """ObjectState ayak izi -> (N,3) dunya cokgeni (ust yuz yuksekliginde)."""
    if s.shape == "disk":
        t = np.linspace(0, 2 * np.pi, 64)
        xy = np.c_[s.pos[0] + s.size[0] * np.cos(t), s.pos[1] + s.size[0] * np.sin(t)]
    else:
        hx, hy = s.size
        c, sn = np.cos(s.yaw), np.sin(s.yaw)
        q = np.array([[sx * hx, sy * hy] for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
        xy = q @ np.array([[c, sn], [-sn, c]]) + s.pos[:2]
    return np.c_[xy, np.full(len(xy), z)]


def project(P, pos, R, fovy, H, W):
    f = 0.5 * H / np.tan(np.deg2rad(fovy) / 2)
    cam = (P - pos) @ R                     # R^T (P - p)
    d = -cam[:, 2]
    u = cam[:, 0] / d * f + (W - 1) / 2
    v = -cam[:, 1] / d * f + (H - 1) / 2
    return np.c_[u, v].astype(np.int32)


def draw(img, s, color, thick=1):
    P, R, fovy = camera_pose(env, dc.camera)
    pts = project(footprint(s, s.table_z + s.thickness), P, R, fovy, dc.height, dc.width)
    cv2.polylines(img, [pts.reshape(-1, 1, 2)], True, color, thick, cv2.LINE_AA)


def label(img, lines, y0=16):
    for i, t in enumerate(lines):
        cv2.putText(img, t, (6, y0 + 16 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (255, 255, 255), 2, cv2.LINE_AA)
        cv2.putText(img, t, (6, y0 + 16 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (0, 0, 0), 1, cv2.LINE_AA)


def frame(step, state_name):
    r = _renderer(env, dc)
    P, R, fovy = camera_pose(env, dc.camera)
    r.update_scene(env.sim.data._data, camera=dc.camera)
    rgb = cv2.cvtColor(r.render().copy(), cv2.COLOR_RGB2BGR)
    try:
        depth, mask, ok = render_rgbd(env, dc)
        f = 0.5 * dc.height / np.tan(np.deg2rad(fovy) / 2)
        if a.source == "noisy":
            depth = depth + rng.normal(size=depth.shape) * depth ** 2 / (f * env.thin.stereo_baseline) * a.sigma
        else:                                              # panel 2: stereo ciftinden uretilen derinlik
            from thinobj.perception.stereo import StereoCfg, ffs_depth, sgbm_depth
            pr, _, _ = camera_pose(env, "stereo_right")
            Bl = float(np.linalg.norm(pr - P))
            rr = _renderer(env, dc)
            def _rgb(n):
                rr.update_scene(env.sim.data._data, camera=n)
                return rr.render().copy()
            fn = ffs_depth if a.source == "ffs" else sgbm_depth
            depth, sok, _ = fn(_rgb("stereo_left"), _rgb("stereo_right"), f, Bl, StereoCfg(block=3))
            ok = ok & sok
        raw = perceive_depth(env, dc, rng)
    except PerceptionError:
        return None
    o = oracle_state(env)
    # panel 1: RGB + ayak izleri
    p1 = rgb.copy()
    draw(p1, o, (0, 255, 0), 1)
    draw(p1, raw, (0, 0, 255), 1)
    if ctx._state is not None:
        draw(p1, ctx._state, (0, 255, 255), 1)
    # panel 2: gurultulu derinlik (masa +-25 cm araligi)
    dz = np.clip((depth - (np.median(depth[ok]) - 0.25)) / 0.5, 0, 1)
    p2 = cv2.applyColorMap((dz * 255).astype(np.uint8), cv2.COLORMAP_TURBO)
    # panel 3: maske
    p3 = np.zeros_like(rgb)
    p3[mask] = (255, 200, 80)
    p3 = cv2.addWeighted(rgb, 0.35, p3, 0.65, 0)
    vis = float(mask.sum() / max(ctx._full_px or mask.sum(), 1))
    panels = [cv2.resize(x, (PW, PH)) for x in (p1, p2, p3)]
    label(panels[0], [f"adim {step}  durum: {state_name}", "yesil=gercek kirmizi=ham algi sari=kontrol"])
    label(panels[1], ["gurultulu derinlik (sigma_d=%.2f px)" % a.sigma] if a.source == "noisy" else ["stereo derinligi: %s" % a.source.upper()])
    label(panels[2], ["maske %d px  gorunurluk %.0f%%" % (mask.sum(), 100 * vis),
                      "kalinlik hata %+.2f mm" % ((raw.thickness - o.thickness) * 1e3),
                      "konum hata %.1f mm" % (np.linalg.norm(raw.pos[:2] - o.pos[:2]) * 1e3),
                      "sekil %s (gercek %s)" % (raw.shape, o.shape)], y0=PH - 70)
    return np.hstack(panels)


os.makedirs(a.out, exist_ok=True)
tag = f"{a.shape}{a.thickness:g}mm_seed{a.seed}_{a.source}" + ("_dokusuz" if a.no_object_texture else "")
vw = cv2.VideoWriter(f"{a.out}/{tag}.mp4", cv2.VideoWriter_fourcc(*"mp4v"), 10, (3 * PW, PH))
steps, saved = 0, 0
while steps < a.max_steps:
    name = fsm.states[fsm.idx][0] if fsm.idx < len(fsm.states) else "bitti"
    act = fsm.step()
    if act is None:
        break
    obs, *_ = env.step(act)
    ctx.obs = obs
    steps += 1
    if steps % a.every == 0:
        fr = frame(steps, name)
        if fr is not None:
            vw.write(fr)
            if saved % 25 == 0:
                cv2.imwrite(f"{a.out}/{tag}_{steps:04d}.png", fr)
            saved += 1
vw.release()
print(f"result: {fsm.result}  steps: {steps}  frames: {saved}")
print(f"video: {a.out}/{tag}.mp4  (+ {a.out}/{tag}_*.png)")

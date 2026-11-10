#!/usr/bin/env python
"""Stereo yontemlerini tek sahnede karsilastir ve PNG olarak kaydet (ekran gerekmez).

Ust satir : sol RGB | sag RGB | simulasyon derinligi (gercek)
Alt satir : SGBM derinlik hatasi | Fast-FoundationStereo derinlik hatasi | sayisal ozet
Hata panelleri nesne cevresine yakinlastirilmistir (gercek derinlige gore, mm; +-8 mm renk araligi, gecersiz piksel = siyah).

  python viz_stereo.py --shape box --thickness 5 --seed 0
  python viz_stereo.py --shape box --thickness 2 --no-object-texture        # dokusuz nesne: SGBM vs FFS farki
  python viz_stereo.py --no-ffs                                             # yalniz SGBM (ffs ortami kurulu degilse)
"""
import argparse
import os

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
p = argparse.ArgumentParser()
p.add_argument("--thickness", type=float, default=5)
p.add_argument("--shape", default="box")
p.add_argument("--seed", type=int, default=0)
p.add_argument("--no-object-texture", action="store_true")
p.add_argument("--no-table-texture", action="store_true")
p.add_argument("--light", type=float, default=1.0)
p.add_argument("--cam-noise", type=float, default=0.0)
p.add_argument("--glare", type=float, default=0.0)
p.add_argument("--blur", type=float, default=0.0)
p.add_argument("--no-ffs", action="store_true")
p.add_argument("--range-mm", type=float, default=8.0, help="hata renk araligi (+-mm)")
p.add_argument("--out", default="results/faz3/viz")
p.add_argument("overrides", nargs="*")
a = p.parse_args()

import cv2
import mujoco

from thinobj.config import load_config
from thinobj.experiments.runner import make_env
from thinobj.perception.depth import DepthCfg, camera_pose, degrade_pair, perceive_depth, render_rgbd, saturated
from thinobj.perception.state import oracle_state
from thinobj.perception.stereo import StereoCfg, ffs_depth, sgbm_depth

ov = [f"env.thin.thickness_mm={a.thickness}", f"env.thin.shape={a.shape}"]
if a.no_object_texture:
    ov.append("env.thin.object_texture=false")
if a.no_table_texture:
    ov.append("env.thin.table_texture=false")
cfg = load_config("configs/oracle.yaml", ov + a.overrides)
env = make_env(cfg)
env.reseed(a.seed)
env.reset()
for _ in range(20):                         # nesne yerlessin
    env.step(np.zeros(env.action_dim))

W, H = 640, 480
r = mujoco.Renderer(env.sim.model._model, H, W)


def rgb(cam):
    r.update_scene(env.sim.data._data, camera=cam)
    return r.render().copy()


L, R = rgb("stereo_left"), rgb("stereo_right")
dcfg = DepthCfg(light=a.light, cam_noise=a.cam_noise, glare=a.glare, blur_px=a.blur)
pl, Rl, fovy = camera_pose(env, "stereo_left")
pr, _, _ = camera_pose(env, "stereo_right")
f = 0.5 * H / np.tan(np.deg2rad(fovy) / 2)
B = float(np.linalg.norm(pr - pl))
dep, mask, ok = render_rgbd(env, DepthCfg())
o = oracle_state(env)

L, R = degrade_pair(L, R, mask, dcfg, np.random.default_rng(a.seed))     # algi ile ayni bozulma (zor sahne)
sat = saturated(L, R, mask, dep, f, B)
methods = {"SGBM": lambda: sgbm_depth(L, R, f, B, StereoCfg(block=3))}
if not a.no_ffs:
    methods["Fast-FoundationStereo"] = lambda: ffs_depth(L, R, f, B, StereoCfg())

ys, xs = np.nonzero(mask)
y0, y1 = max(ys.min() - 40, 0), min(ys.max() + 40, H)
x0, x1 = max(xs.min() - 60, 0), min(xs.max() + 60, W)
PW, PH = 480, 360


def fit(img):
    return cv2.resize(img, (PW, PH), interpolation=cv2.INTER_NEAREST)


def txt(img, lines, y=18, color=(255, 255, 255)):
    for i, t in enumerate(lines):
        cv2.putText(img, t, (6, y + 17 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(img, t, (6, y + 17 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 1, cv2.LINE_AA)


def err_panel(z, valid, title):
    e = np.clip((z - dep) * 1e3 / a.range_mm, -1, 1)
    im = cv2.applyColorMap(((e * 0.5 + 0.5) * 255).astype(np.uint8), cv2.COLORMAP_JET)
    im[~(valid & ok)] = 0
    cnt, _ = cv2.findContours(mask.astype(np.uint8), cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
    cv2.drawContours(im, cnt, -1, (255, 255, 255), 1)
    p = fit(im[y0:y1, x0:x1])
    txt(p, [title, "beyaz = nesne siniri (zoom)"])
    return p


summary = [f"{a.shape} {a.thickness:g} mm, seed {a.seed}",
           "isik %.2f gurultu %.1f parlama %.2f odakdisi %.1f" % (a.light, a.cam_noise, a.glare, a.blur),
           "doymus (gecersiz) nesne pikseli: %d / %d" % ((sat & mask).sum(), mask.sum()),
           "nesne dokusu: %s  masa dokusu: %s" % ("YOK" if a.no_object_texture else "var", "YOK" if a.no_table_texture else "var"),
           "gercek kalinlik %.2f mm" % (o.thickness * 1e3), ""]
panels_err = []
for name, fn in methods.items():
    z, valid, _ = fn()
    om = mask & valid
    e = (z - dep)[om] * 1e3 if om.any() else np.array([np.nan])
    from dataclasses import replace
    try:
        st = perceive_depth(env, replace(dcfg, source="sgbm" if name == "SGBM" else "ffs"), np.random.default_rng(a.seed))
    except Exception as ex:
        summary += [f"{name}: OLCUM REDDEDILDI", f"  {ex}", ""]
        panels_err.append(err_panel(z, valid, f"{name}: derinlik hatasi (mm)"))
        continue
    summary += [f"{name}:",
                "  gecerli piksel (tum) %%%.0f  nesne ust yuz %%%.0f" % (100 * (valid & ok).mean(), 100 * om.sum() / mask.sum()),
                "  nesne derinlik hatasi medyan %+.2f mm" % np.nanmedian(e),
                "  KALINLIK tahmini %.2f mm (hata %+.2f)" % (st.thickness * 1e3, (st.thickness - o.thickness) * 1e3), ""]
    panels_err.append(err_panel(z, valid, f"{name}: derinlik hatasi (mm, +-{a.range_mm:g})"))

top = np.hstack([fit(cv2.cvtColor(L, cv2.COLOR_RGB2BGR)), fit(cv2.cvtColor(R, cv2.COLOR_RGB2BGR))])
dz = np.clip((dep - (np.median(dep) - 0.25)) / 0.5, 0, 1)
d_panel = fit(cv2.applyColorMap((dz * 255).astype(np.uint8), cv2.COLORMAP_TURBO))
txt(top[:, :PW], ["sol RGB (stereo_left)" + (" + bozulma" if dcfg.glare or dcfg.cam_noise or dcfg.blur_px or dcfg.light != 1 else "")])
txt(top[:, PW:], ["sag RGB (stereo_right)"])
txt(d_panel, ["simulasyon derinligi (gercek)"])
sp = np.zeros((PH, PW, 3), np.uint8)
txt(sp, summary, y=20)
while len(panels_err) < 2:
    panels_err.append(np.zeros((PH, PW, 3), np.uint8))
img = np.vstack([np.hstack([top, d_panel]), np.hstack(panels_err[:2] + [sp])])
os.makedirs(a.out, exist_ok=True)
tag = f"stereo_{a.shape}{a.thickness:g}mm_seed{a.seed}" + (f"_parlama{a.glare:g}" if a.glare else "") + (f"_isik{a.light:g}" if a.light != 1 else "") + (f"_gurultu{a.cam_noise:g}" if a.cam_noise else "") + ("_dokusuz" if a.no_object_texture else "")
path = f"{a.out}/{tag}.png"
cv2.imwrite(path, img)
print("kaydedildi:", path)

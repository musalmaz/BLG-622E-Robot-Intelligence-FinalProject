#!/usr/bin/env python
"""Faz 3: sistemi robosuite penceresinde CANLI izle (ekran gerekir; DISPLAY ayarli olmali).

Iki pencere acilir:
  1) MuJoCo viewer penceresi (robosuite ortaminin ayni modeli/verisi; fare ile dondur/yakinlastir, baslangic kamerasi: --camera)
  2) algi paneli (OpenCV): algi kamerasi + ayak izleri. YESIL = gercek (oracle), SARI = kontrolun kullandigi durum,
     KIRMIZI (--raw) = o anki ham algi (ek algi cagrisi: stereo'da yavaslatir)
Tus: q / ESC = cik, bosluk = duraklat/devam, n = sonraki bolum.

  python run_live.py --thickness 5 --shape box                                   # oracle
  python run_live.py --perception noisy_depth --thickness 2 --shape disk
  python run_live.py --perception sgbm --mask rgb --raw                          # gercek RGB bolutleme (mor kontur)
  python run_live.py --perception sgbm --no-object-texture --raw
  python run_live.py --perception ffs --speed 0.5 --panel-every 8                 # FFS: ayni anda baska FFS sureci calistirma (GPU)
  python run_live.py --no-panel --camera sideview                                  # yalniz robosuite penceresi
  python run_live.py --perception noisy_depth --perturb --monitor both --episodes 20 --seed 300000
      # Faz 5: kontrol bilerek bozulur (--perturb), hata izleyicileri canli calisir (kural + ogrenilmis), panelde tahmin ve alarm
  python run_live.py --perception noisy_depth --perturb --monitor learned --recovery --episodes 20 --seed 300000
      # Faz 6: ayni, ama izleyici alarmi/primitif hatasi duzeltme baslatir (--recovery yoksa yalniz izlenir, duzeltme yok)
"""
import argparse
import os
import time

import numpy as np

p = argparse.ArgumentParser()
p.add_argument("--thickness", type=float, default=5)
p.add_argument("--shape", default="box")
p.add_argument("--seed", type=int, default=0)
p.add_argument("--episodes", type=int, default=5, help="ardisik bolum sayisi (tohum seed, seed+1, ...)")
p.add_argument("--perception", default="oracle", choices=["oracle", "noisy_depth", "sgbm", "ffs"])
p.add_argument("--mask", default="sim", choices=["sim", "rgb"], help="nesne maskesi: simulasyon | egitilmis U-Net (panelde mor kontur)")
p.add_argument("--no-object-texture", action="store_true")
p.add_argument("--camera", default="frontview", help="viewer baslangic kamerasi (model kamera adi: frontview, agentview, stereo_left, ...)")
p.add_argument("--speed", type=float, default=1.0, help="1 = gercek zaman (control_freq), 0 = sinirsiz hizli")
p.add_argument("--no-panel", action="store_true", help="algi panelini acma")
p.add_argument("--raw", action="store_true", help="panelde ham algiyi da ciz (kirmizi)")
p.add_argument("--panel-every", type=int, default=4, help="panel kac adimda bir guncellensin")
p.add_argument("--monitor", default="none", choices=["none", "rule", "learned", "both"], help="Faz 5 hata izleyicisi")
p.add_argument("--monitor-model", default="data/monitor/gru.pt")
p.add_argument("--recovery", action="store_true", help="Faz 6: kapali cevrim duzeltme (izleyici --monitor ile secilir; none = yalniz primitif hatalari)")
p.add_argument("--confirm", type=int, default=5, help="alarm icin ayni sinifin ardisik adim sayisi")
p.add_argument("--perturb", action="store_true", help="Faz 4 bozucularini uygula (hata uretir); --p-nominal ile bozulmayan oran")
p.add_argument("--p-nominal", type=float, default=0.25)
p.add_argument("--max-steps", type=int, default=1500)
p.add_argument("--config", default="configs/oracle.yaml")
p.add_argument("overrides", nargs="*")
a = p.parse_args()
if not os.environ.get("DISPLAY"):
    raise SystemExit("DISPLAY yok: canli pencere icin ekran gerekir. Ekransiz: viz_perception.py (mp4/PNG).")
# Algi renderer'i EGL'de kalir. Robosuite'un kendi penceresi (has_renderer=True, GLFW) ile ayni surecte ikinci bir GL baglami
# GLX BadAccess ile cokuyor (denendi); bu yuzden pencere icin mujoco.viewer.launch_passive kullanilir.
os.environ.setdefault("MUJOCO_GL", "egl")

import cv2
import mujoco
import mujoco.viewer

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx, StrategyFSM
from thinobj.control.recovery import make_fsm
from thinobj.experiments.runner import make_env
from thinobj.perception.depth import DepthCfg, PerceptionError, camera_pose, perceive_depth
from thinobj.perception.state import oracle_state

ov = [f"env.thin.thickness_mm={a.thickness}", f"env.thin.shape={a.shape}", "control.overhang_mode=adaptive",
      f"log.video_camera={a.camera}", "log.video=false"]
if a.perception == "oracle":
    ov.append("ablation.perception=oracle")
elif a.perception == "noisy_depth":
    ov.append("ablation.perception=noisy_depth")
else:
    ov += ["ablation.perception=stereo", f"perception.stereo_method={a.perception}"]
if a.mask == "rgb":
    ov.append("perception.mask_source=rgb")
if a.no_object_texture:
    ov.append("env.thin.object_texture=false")
ov.append(f"ablation.recovery_on={'true' if a.recovery else 'false'}")     # without --recovery failures are observed, not corrected
if a.recovery:
    ov += [f"ablation.monitor={'none' if a.monitor == 'none' else a.monitor}", f"recovery.confirm={a.confirm}",
           f"recovery.model={a.monitor_model}"]
cfg = load_config(a.config, ov + a.overrides)
env = make_env(cfg, render=False)
PW, PH = 640, 480
panel_on = not a.no_panel
src = {"oracle": "noisy", "noisy_depth": "noisy"}.get(a.perception, a.perception)
dc = DepthCfg(width=cfg.perception.width, height=cfg.perception.height, sigma_disp_px=cfg.perception.sigma_disp_px, source=src,
               mask_source=a.mask)


def footprint(s, z):
    if s.shape == "disk":
        t = np.linspace(0, 2 * np.pi, 64)
        xy = np.c_[s.pos[0] + s.size[0] * np.cos(t), s.pos[1] + s.size[0] * np.sin(t)]
    else:
        hx, hy = s.size
        c, sn = np.cos(s.yaw), np.sin(s.yaw)
        q = np.array([[sx * hx, sy * hy] for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
        xy = q @ np.array([[c, sn], [-sn, c]]) + s.pos[:2]
    return np.c_[xy, np.full(len(xy), z)]


def draw(img, s, color):
    P, R, fovy = camera_pose(env, dc.camera)
    f = 0.5 * dc.height / np.tan(np.deg2rad(fovy) / 2)
    cam = (footprint(s, s.table_z + s.thickness) - P) @ R
    d = -cam[:, 2]
    uv = np.c_[cam[:, 0] / d * f + (dc.width - 1) / 2, -cam[:, 1] / d * f + (dc.height - 1) / 2].astype(np.int32)
    cv2.polylines(img, [uv.reshape(-1, 1, 2)], True, color, 1, cv2.LINE_AA)


def panel(ctx, step, name, rng):
    r = getattr(env, "_live_renderer", None)
    model = env.sim.model._model
    if r is None or r.model is not model:
        if r is not None:
            r.close()
        r = env._live_renderer = mujoco.Renderer(model, dc.height, dc.width)
    r.update_scene(env.sim.data._data, camera=dc.camera)
    img = cv2.cvtColor(r.render().copy(), cv2.COLOR_RGB2BGR)
    if a.mask == "rgb":                                   # U-Net maskesi: mor kontur
        from thinobj.perception.segnet import get_model
        m = get_model(dc.seg_weights).predict(cv2.cvtColor(img, cv2.COLOR_BGR2RGB)).astype(np.uint8)
        cnt, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_NONE)
        cv2.drawContours(img, cnt, -1, (255, 0, 255), 1)
    o = oracle_state(env)
    draw(img, o, (0, 255, 0))
    if ctx._state is not None:
        draw(img, ctx._state, (0, 255, 255))
    if a.raw and a.perception != "oracle":
        try:
            draw(img, perceive_depth(env, dc, rng), (0, 0, 255))
        except PerceptionError:
            pass
    txt = [f"adim {step}  durum: {name}", f"algi: {a.perception}   yesil=gercek sari=kontrol" + ("  kirmizi=ham" if a.raw else "") + ("  mor=RGB maske" if a.mask == "rgb" else "")]
    for k in monitors:
        st = mstate[k]
        al = f"  ALARM {CLASSES[st['alarm'][1]]} @{st['alarm'][0]}" if st["alarm"] else ""
        txt.append(f"izleyici {k}: {CLASSES[st['cur']]}{al}")
    cl = getattr(fsm_ref[0], "log", []) if fsm_ref else []
    if cl:
        txt.append(f"duzeltme x{len(cl)}: {cl[-1]['type']} -> {cl[-1]['action']}")
    if ctx._state is not None:
        txt.append("kalinlik tahmin %.2f mm (gercek %.2f)  konum hata %.1f mm" % (
            ctx._state.thickness * 1e3, o.thickness * 1e3, np.linalg.norm(ctx._state.pos[:2] - o.pos[:2]) * 1e3))
    img = cv2.resize(img, (PW, PH))
    for i, t in enumerate(txt):
        col = (255, 255, 255)
        if t.startswith("izleyici"):
            col = (80, 80, 255) if "ALARM" in t else ((0, 200, 255) if "normal" not in t else (120, 255, 120))
        cv2.putText(img, t, (6, 18 + 18 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3, cv2.LINE_AA)
        cv2.putText(img, t, (6, 18 + 18 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, col, 1, cv2.LINE_AA)
    return img


monitors = {}
fsm_ref = []
if a.monitor in ("rule", "both"):
    from thinobj.monitor.rules import RuleMonitor
    monitors["rule"] = RuleMonitor()
if a.monitor in ("learned", "both"):
    from thinobj.monitor.learned import load as load_learned
    monitors["learned"] = load_learned(a.monitor_model)[0]
from thinobj.monitor.dataset import CLASSES
from thinobj.data.perturb import sample as sample_perturb
from thinobj.data.signals import StepRecorder
mstate = {}


def monitor_reset():
    for k, m in monitors.items():
        m.reset()
        mstate[k] = dict(cur=0, run=0, alarm=None)


def monitor_step(x, step):
    for k, m in monitors.items():
        st = mstate[k]
        c = m.step(x)
        st["run"] = st["run"] + 1 if (c != 0 and c == st["cur"]) else (1 if c != 0 else 0)
        st["cur"] = c
        if st["alarm"] is None and st["run"] >= a.confirm:
            st["alarm"] = (step, c)
            print(f"  !! ALARM [{k}] step {step}: {CLASSES[c]}", flush=True)


dt = 1.0 / cfg.env.control_freq
quit_all, paused = False, False
try:
    for ep in range(a.episodes):
        seed = a.seed + ep
        env.reseed(seed)
        fams = []
        if a.perturb:
            cfg.perturb, fams = sample_perturb(np.random.default_rng([seed, 0]), a.p_nominal)
        obs = env.reset()
        arm = ArmController(env, cfg)
        ctx = Ctx(env, cfg, arm, obs, seed=seed)
        fsm = make_fsm(ctx, cfg.control.strategy)
        shown = 0
        fsm_ref[:] = [fsm]
        rng = np.random.default_rng(seed + 1000)
        rec = StepRecorder(env, cfg) if monitors else None
        monitor_reset()
        steps, next_ep = 0, False
        model, data = env.sim.model._model, env.sim.data._data
        viewer = mujoco.viewer.launch_passive(model, data)       # env.reset() modeli yeniden yukler: bolum basina yeni pencere
        try:
            cid = model.camera(a.camera).id
            viewer.cam.type, viewer.cam.fixedcamid = mujoco.mjtCamera.mjCAMERA_FIXED, cid
        except KeyError:
            pass
        print(f"episode {ep + 1}/{a.episodes} seed {seed}: {a.shape} {a.thickness:g} mm, perception={a.perception}"
              + (f", perturbations: {','.join(fams) or 'nominal'}" if a.perturb else ""), flush=True)
        while steps < a.max_steps and not quit_all and not next_ep:
            t0 = time.time()
            if not viewer.is_running():
                quit_all = True
                break
            if not paused:
                name = fsm.states[fsm.idx][0] if fsm.idx < len(fsm.states) else "bitti"
                ph = fsm.idx
                act = fsm.step()
                if act is None:
                    break
                obs, *_ = env.step(act)
                ctx.obs = obs
                steps += 1
                for l in getattr(fsm, "log", [])[shown:]:
                    print(f"  >> CORRECTION step {steps}: {l['type']} ({l['source']}) -> {l['action']}", flush=True)
                shown = len(getattr(fsm, "log", []))
                if monitors:
                    monitor_step(rec.record(obs, act, ph, ctx._state, ctx.fresh)[0], steps)
                viewer.sync()
            else:
                viewer.sync()
            if panel_on and (steps % a.panel_every == 0 or paused):
                cv2.imshow("algi paneli", panel(ctx, steps, name if not paused else "duraklatildi", rng))
            key = cv2.waitKey(1) & 0xFF if panel_on else -1
            if key in (ord("q"), 27):
                quit_all = True
            elif key == ord(" "):
                paused = not paused
            elif key == ord("n"):
                next_ep = True
            if a.speed > 0 and not paused:
                time.sleep(max(0.0, dt / a.speed - (time.time() - t0)))
        ok = bool(env._check_success())
        print(f"  result: {fsm.result}  success={ok}  steps={steps}", flush=True)
        for k, st in mstate.items():
            print(f"  monitor {k}: " + (f"alarm {CLASSES[st['alarm'][1]]} at step {st['alarm'][0]}" if st["alarm"] else "no alarm"),
                  flush=True)
        t_end = time.time() + 1.5                      # bolum sonunu bir an goster
        while time.time() < t_end and not quit_all and viewer.is_running():
            viewer.sync()
            if panel_on and cv2.waitKey(30) & 0xFF in (ord("q"), 27):
                quit_all = True
        viewer.close()
        if quit_all:
            break
finally:
    cv2.destroyAllWindows()
    env.close()

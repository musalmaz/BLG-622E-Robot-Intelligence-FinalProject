#!/usr/bin/env python
"""Faz 3: RGB bolutleme icin egitim verisi. Oracle bolumleri calistirir, her N adimda sol kameradan (stereo_left)
sabit bir ROI kirpimi (RGB) ve simulasyon nesne maskesini kaydeder (kol kapatmasi, kaldirma dahil).

  python collect_seg_data.py --split train --configs 0 1      # configs: 0..5 = (box,disk) x (2,5,10 mm)
Splits: train/val/test use the SEEN asset pool; utest_inst = held-out instances (same classes, unseen covers);
        utest_cls = held-out classes (painting, cutting board). The utest_* splits only make sense for the box configs 0 1 2.
Output: data/seg/<split>_<shape>_<thickness>mm.npz  (rgb uint8 (N,H,W,3), mask uint8 (N,H,W), meta, asset (N,) str)
"""
import argparse
import os

import numpy as np

os.environ.setdefault("MUJOCO_GL", "egl")
p = argparse.ArgumentParser()
p.add_argument("--split", required=True, choices=["train", "val", "test", "utest_inst", "utest_cls"])
p.add_argument("--configs", type=int, nargs="*", default=list(range(6)))
p.add_argument("--episodes", type=int, default=None)
p.add_argument("--every", type=int, default=8)
p.add_argument("--out", default="data/seg")
a = p.parse_args()
EPS = {"train": 16, "val": 4, "test": 4, "utest_inst": 6, "utest_cls": 6}
SEED0 = {"train": 1000, "val": 5000, "test": 9000, "utest_inst": 13000, "utest_cls": 17000}      # ayrik tohum araliklari
CONFIGS = [(sh, th) for sh in ("box", "disk") for th in (2, 5, 10)]
X0, X1, Y0, Y1 = 96, 448, 48, 304                      # ROI (nesne + kol/kaldirma bu kutuda kaliyor)

from thinobj.config import load_config
from thinobj.env.pools import override
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx, StrategyFSM
from thinobj.experiments.runner import make_env
from thinobj.perception.depth import DepthCfg, PerceptionError, _renderer, render_rgbd

os.makedirs(a.out, exist_ok=True)
for ci in a.configs:
    sh, th = CONFIGS[ci]
    cfg = load_config("configs/oracle.yaml", [f"env.thin.thickness_mm={th}", f"env.thin.shape={sh}",
                                              "control.overhang_mode=adaptive",
                                              *override({"utest_inst": "unseen_instance", "utest_cls": "unseen_class"}.get(a.split, "seen"))])
    env = make_env(cfg)
    dc = DepthCfg()
    rgbs, masks, meta, assets = [], [], [], []
    for e in range(a.episodes or EPS[a.split]):
        seed = SEED0[a.split] + 100 * ci + e
        env.reseed(seed)
        obs = env.reset()
        ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
        fsm = StrategyFSM(ctx, cfg.control.strategy)
        n = 0
        while n < 1500:
            act = fsm.step()
            if act is None:
                break
            obs, *_ = env.step(act)
            ctx.obs = obs
            n += 1
            if n % a.every:
                continue
            try:
                _, m, _ = render_rgbd(env, dc)
            except PerceptionError:
                continue                                  # nesne neredeyse hic gorunmuyor
            r = _renderer(env, dc)
            r.update_scene(env.sim.data._data, camera=dc.camera)
            rgb = r.render().copy()
            rgbs.append(rgb[Y0:Y1, X0:X1])
            masks.append(m[Y0:Y1, X0:X1].astype(np.uint8))
            meta.append((seed, n, int(m.sum())))
            assets.append(env.obj_info.get("asset") or sh)
        print(f"{a.split} {sh} {th} mm seed {seed}: {fsm.result}, frames {len(rgbs)}", flush=True)
    env.close()
    np.savez_compressed(f"{a.out}/{a.split}_{sh}_{th}mm.npz", rgb=np.array(rgbs), mask=np.array(masks),
                        meta=np.array(meta), asset=np.array(assets), roi=np.array([X0, X1, Y0, Y1]))

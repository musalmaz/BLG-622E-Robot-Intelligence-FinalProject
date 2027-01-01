#!/usr/bin/env python3
"""Masks of both cameras against the simulator's, on isaac/capture_scenes.py images: the detector's way (now) and the VLM's list of the scene first
(tools/vision_front.py from_scene). The right image gets the class found in the left one, as in isaac/vision_client.py.
  ~/musa_work/robometer/env/bin/python tools/vlm_scene_eval.py <dir> [...] [--every 1] --out x.jsonl     (ollama running)"""
import argparse
import json
import os
import sys
import time

import numpy as np

for m in ("isaacsim", "omni", "pxr", "carb"):
    sys.modules[m] = None
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../isaac"))
import vlm_locate  # noqa: E402
from perception import StereoSetup  # noqa: E402
from robot_cell import LiveRig  # noqa: E402
from skill_c import Cfg  # noqa: E402
from skill_pen import HIGH_BASE, TOP_CAM  # noqa: E402
from vision_client import table_mask  # noqa: E402
from vision_front import Front  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("dirs", nargs="+")
p.add_argument("--every", type=int, default=1)
p.add_argument("--out", required=True)
a = p.parse_args()
F, tables = Front(), {}


class Env:
    def __init__(self, cfg):
        self.cfg, self.edge_y = cfg, cfg.table_size[1] / 2


def iou(m, g):
    return round(float((m & g).sum() / max((m | g).sum(), 1)), 3) if m is not None else 0.0


with open(a.out, "w") as f:
    for d in a.dirs:
        R = []
        for r in list(map(json.loads, open(f"{d}/rows.jsonl")))[::a.every]:
            z, pen = np.load(f"{d}/{r['i']}.npz"), r["family"] == "pen"
            if pen not in tables:
                rig = LiveRig(Env(Cfg(robot_base=HIGH_BASE) if pen else Cfg()), StereoSetup(footprint="topray", **(TOP_CAM if pen else {})), lambda: (z["left"], z["right"]))
                tables[pen] = [table_mask(rig, s) for s in ("left", "right")]
            o = dict(dir=d, i=r["i"], family=r["family"], asset=r["asset"])
            for arm, kw in (("now", {}), ("scene", dict(scene=vlm_locate.scene, locate=vlm_locate.ask))):
                t = time.time()
                L = F(z["left"], "", tables[pen][0], **kw)
                mode = "" if L["cls"] == "none" else L["cls"]
                Q = F(z["right"], mode, tables[pen][1], **kw)
                o[arm] = dict(cls=L["cls"], word=L["word"], left=iou(L["obj"], z["obj_l"]), right=iou(Q["obj"], z["obj_r"]), mug=iou(L["fix"], z["fix_l"]) if pen else None, s=round(time.time() - t, 2))
            R.append(o)
            f.write(json.dumps(o) + "\n")
            f.flush()
        n = len(R)
        print("/".join(d.split("/")[-2:]), n, *(f"| {k}: class {sum((r[k]['cls'] == 'pen_holder') == (r['family'] == 'pen') for r in R)}, left {sum(r[k]['left'] > .8 for r in R)}, right "
              f"{sum(r[k]['right'] > .8 for r in R)}, both {sum(min(r[k]['left'], r[k]['right']) > .8 for r in R)}, mean {np.mean([r[k]['left'] for r in R]):.3f}"
              + (f", mug {sum(r[k]['mug'] > .8 for r in R)}" if R[0]["family"] == "pen" else "") + f", {np.median([r[k]['s'] for r in R]):.2f} s" for k in ("now", "scene")), flush=True)

#!/usr/bin/env python3
"""Which skill? A local VLM (qwen3-vl through ollama, images stay on this machine) chooses between L (push over the edge), B (pull out of the holder) and
G (pinch the cloth), against the rule in isaac/e2e.py (classify + run_material), on isaac/capture_scenes.py images.
  rule: ~/musa_work/robometer/env/bin/python tools/vlm_select.py rule <dir> [...]      -> <dir>/rule.jsonl    (tools/vision_server.py running)
  vlm:  ~/musa_work/robometer/env/bin/python tools/vlm_select.py vlm <dir> [...] --q 0 1 2 3      -> <dir>/vlm_q<k>.jsonl    (ollama running)
Scores: tools/summarize_vlm_select.py"""
import argparse
import base64
import io
import json
import math
import os
import sys
import time
import urllib.request

import numpy as np
from PIL import Image

from vlm_locate import told

URL = "http://127.0.0.1:11434/api/generate"
TRUE = dict(flat="L", plate="L", pen="B", cloth="G", flatlab="G")
SKILLS = dict(L="push a rigid thing that lies flat on the table (book, box, board, disk, plate, device) over the table edge and grip it there",
              B="pull a pen or another thin stick out of the mug or holder in which it stands",
              G="press the fingers down on cloth, towel, scarf or clothing and pinch a fold of it")
ROLE = "A robot with a two-finger gripper has to pick up the one object on the table. "
NOT = "The white robot arm, its gripper and the table are not the object. "
WHAT = dict(L="a rigid object such as a book, box, board, plate or device", B="a pen or another thin stick standing in a mug", G="cloth, towel, scarf or clothing")
# images (whole scene, enlarged object), measured numbers given, options: the skills or what the object is, describes the object first
Q = (("w", False, SKILLS, False), ("w", True, SKILLS, False), ("wc", False, SKILLS, False), ("wc", True, SKILLS, False),
     ("wc", False, WHAT, False), ("c", False, WHAT, False), ("wc", False, SKILLS, True))
BEST = 5                         # chosen on the development images; used by tools/vision_server.py
DESCRIBE = "What is the object on the table, and is it soft (cloth) or rigid? Look at its surface and its edges. One short sentence."


def prompt(k, letters, meas, shown):
    _, num, opt, _ = Q[k]
    t = (ROLE if opt is SKILLS else "") + (NOT if "w" in shown else "") + ("The first image is the whole scene, the second one the object enlarged. " if shown == "wc" else "")
    if num and meas:
        t += "Measured by the stereo cameras: " + meas + ". "
    head = "Choose the skill that fits:" if opt is SKILLS else "What is the object lying on the table?"
    return t + head + "\n" + "\n".join(f"{a}: {opt[s]}" for a, s in letters) + "\nAnswer with one letter."


def measured(r):
    """Numbers of the rule's row in words: what the cameras measured, no conclusion"""
    h, out = r.get("h"), []
    if r.get("size_cm"):
        out.append("object about {:.0f} x {:.0f} cm".format(*r["size_cm"]))
    if h is not None and abs(h) < 150:
        out.append(f"its outline is {max(h, 0):.0f} mm above the table")
    return ", ".join(out)


def _png(im):
    f = io.BytesIO()
    Image.fromarray(im).save(f, "PNG")
    return base64.b64encode(f.getvalue()).decode()


def crop_of(rgb, box, pad=25):
    x0, y0, x1, y1 = (int(v) for v in box)
    im = Image.fromarray(rgb[max(y0 - pad, 0):y1 + pad, max(x0 - pad, 0):x1 + pad])
    k = 448 / max(im.size)
    return np.asarray(im.resize((max(round(im.width * k), 32), max(round(im.height * k), 32))))


def choose(rgb, k=0, box=None, meas="", order="LBG", model="qwen3-vl:4b", gpu=True, command=""):
    """-> ({skill: log probability}, seconds)"""
    letters, shown = list(zip("ABC", order)), Q[k][0] if box else "w"
    ims = [_png(rgb)] * ("w" in shown) + [_png(crop_of(rgb, box)) for _ in range("c" in shown)]
    chat = "<|im_start|>user\n" + "".join(f"[img-{i}]" for i in range(len(ims)))
    end, opts = "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n", {} if gpu else dict(num_gpu=0)

    def ask(text, n, **kw):
        body = dict(model=model, raw=True, stream=False, images=ims, keep_alive="30m", options=dict(temperature=0, num_predict=n, **opts), prompt=text, **kw)
        return json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode()), timeout=280))
    t = time.time()
    if Q[k][3]:
        chat += (NOT + DESCRIBE + end)
        chat += ask(chat, 50)["response"].strip() + "<|im_end|>\n<|im_start|>user\n"
    r = ask(chat + told(command) + prompt(k, letters, meas, shown) + end, 1, logprobs=True, top_logprobs=20)
    top = {}
    for c in r["logprobs"][0]["top_logprobs"]:
        top.setdefault(c["token"].strip(), c["logprob"])
    return {s: round(top.get(a, -30.0), 3) for a, s in letters}, time.time() - t


def allowed(r):
    """Skills the measurements permit: no cloth pinch on an object with a height, no pull without a pen in a seen holder, no push beside a holder"""
    h, pen = r.get("h"), r["cls"] == "pen_holder"
    return {"B"} if pen else {"L"} | (set() if h is not None and h > 4 else {"G"})


def run_rule(dirs):
    for m in ("isaacsim", "omni", "pxr", "carb"):
        sys.modules[m] = None
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "../isaac"))
    import e2e
    import vision_client
    from perception import StereoSetup, backproject
    from robot_cell import LiveRig
    from skill_c import Cfg
    from skill_pen import HIGH_BASE, TOP_CAM
    e2e.VISION, vision_client.SELECT, vision_client.LOCATE = True, "rule", ""

    class Env:
        def __init__(self, cfg):
            self.cfg, self.edge_y = cfg, cfg.table_size[1] / 2
    for d in dirs:
        with open(f"{d}/rule.jsonl", "w") as f:
            for row in map(json.loads, open(f"{d}/rows.jsonl")):
                z, pen = np.load(f"{d}/{row['i']}.npz"), row["family"] == "pen"
                env = Env(Cfg(robot_base=HIGH_BASE) if pen else Cfg())
                rig = LiveRig(env, StereoSetup(footprint="topray", **(TOP_CAM if pen else {})), lambda: (z["left"], z["right"]))
                vision_client.attach(rig)
                vision_client.start_episode(rig)
                cls, c = e2e.classify(env, rig)
                obj = e2e._seg_masks(rig)[0]
                h, m = c.get("outline_h_mm"), c.get("cloth_margin", -99.0)
                h = None if h is None or not math.isfinite(h) else round(h, 1)
                # as run_e2e_episode / run_material: a doubtful "flat" gets the cloth pinch first
                unsure = cls == "flat" and m > e2e.CLOTH_UNSURE and not (h is not None and h > 1000 * e2e.CLOTH_OUTLINE_MAX)
                sk = {"pen_holder": "B", "plate": "L", "flat": "G" if unsure else "L", "cloth": "G", "none": None}[cls]
                out = dict(i=row["i"], family=row["family"], asset=row["asset"], cls=cls, skill=sk, h=h, margin=m, word=c.get("word"),
                           iou=round(float((obj & z["obj_l"]).sum() / max((obj | z["obj_l"]).sum(), 1)), 3), size_cm=None, box=None)
                if obj.sum() > 50:
                    ys, xs = np.nonzero(obj)
                    out["box"] = [int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1]
                    if cls != "pen_holder":                         # on the table plane
                        s, p = rig.s, np.asarray(rig.cams["left"][1])
                        D = backproject(np.ones((s.height, s.width)), rig.R, np.zeros(3), rig.f_px, s.height, s.width)[ys, xs]
                        P = (D[:, :2] * ((env.cfg.table_z - p[2]) / D[:, 2])[:, None])
                        P = P - P.mean(0)
                        e = np.linalg.svd(P[:: max(len(P) // 3000, 1)], full_matrices=False)[2]
                        out["size_cm"] = sorted((round(float(np.ptp(np.percentile(P @ v, [1, 99]))) * 100, 1) for v in e), reverse=True)
                f.write(json.dumps(out) + "\n")
                f.flush()
        print("[rule]", d, flush=True)


def run_vlm(dirs, qs, order, model):
    for d in dirs:
        rule = {r["i"]: r for r in map(json.loads, open(f"{d}/rule.jsonl"))}
        for k in qs:
            tag = f"q{k}" + ("" if order == "LBG" else "_" + order) + ("" if model == "qwen3-vl:4b" else "_" + model.replace(":", "-"))
            with open(f"{d}/vlm_{tag}.jsonl", "w") as f:
                for i, r in rule.items():
                    p, s = choose(np.load(f"{d}/{i}.npz")["left"], k, r["box"], measured(r), order, model)
                    f.write(json.dumps(dict(i=i, p=p, s=round(s, 2))) + "\n")
        print("[vlm]", d, flush=True)


if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("what", choices=["rule", "vlm"])
    a.add_argument("dirs", nargs="+")
    a.add_argument("--q", type=int, nargs="+", default=[0, 1, 2, 3])
    a.add_argument("--order", default="LBG", help="which skill is A, B, C")
    a.add_argument("--model", default="qwen3-vl:4b")
    a = a.parse_args()
    run_rule(a.dirs) if a.what == "rule" else run_vlm(a.dirs, a.q, a.order, a.model)

#!/usr/bin/env python3
"""Where is the object? Box from a local VLM (qwen3-vl through ollama, images stay on this machine), mask from SAM 2 in it, against the current front end
(tools/vision_front.py), on isaac/capture_scenes.py images. IoU with the simulator's mask.
  ~/musa_work/robometer/env/bin/python tools/vlm_locate.py <dir with rows.jsonl> [...] --q 0 1 2 --out x.jsonl [--every 1]"""
import argparse
import base64
import io
import json
import re
import time
import urllib.request

import numpy as np
from PIL import Image

URL = "http://127.0.0.1:11434/api/generate"
TAIL = ' Answer only with JSON: {"bbox_2d": [x1, y1, x2, y2], "label": "..."}'
Q = ("Locate the object that lies on the table. The table, the robot arm and its gripper are not the object." + TAIL,
     "A robot has to pick up one object from the table top. It can be small or as large as the table, and it can be cloth, clothing or rigid. "
     "Give the tight box around the whole object, not the table itself and not the robot." + TAIL,
     "What lies on the table? Give its name and the tight box around all of it. Ignore the robot and the table top." + TAIL)

SCENE = ('List every separate object that lies or stands on the table, also an object standing inside another one. Not the table, not the robot. '
         'Answer only with a JSON list: [{"bbox_2d": [x1, y1, x2, y2], "label": "short name"}]')
ITEM = re.compile(r'\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\](?:\s*,\s*"label"\s*:\s*"([^"]*))?')


def told(command):
    """A user's command in front of a question; no command, no change"""
    return f'The command given to the robot is: "{command}". ' if command else ""


def scene(rgb, model="qwen3-vl:4b", gpu=True, command=""):
    """-> [(name, box xyxy in pixels)] of everything on the table"""
    H, W = rgb.shape[:2]
    out = []
    for m in ITEM.finditer(_generate(rgb, told(command) + SCENE, 250, model, gpu)):
        b = [float(v) * s / 1000 for v, s in zip(m.groups()[:4], (W, H, W, H))]
        if b[2] > b[0] + 2 and b[3] > b[1] + 2:
            out.append(((m[5] or "object").lower(), b))
    return out


def _generate(rgb, q, n, model, gpu):
    f = io.BytesIO()
    Image.fromarray(rgb).save(f, "PNG")
    body = dict(model=model, raw=True, stream=False, images=[base64.b64encode(f.getvalue()).decode()], keep_alive="30m",
                options=dict(temperature=0, num_predict=n, **({} if gpu else dict(num_gpu=0))), prompt=f"<|im_start|>user\n[img-0]{q}<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
    return json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode()), timeout=280))["response"]


def ask(rgb, q=Q[2], model="qwen3-vl:4b", gpu=True):
    """-> (box xyxy in pixels or None, label, seconds); the model answers in thousandths of the image"""
    t = time.time()
    r = _generate(rgb, q, 80, model, gpu)
    n, w = re.search(r"\[\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*,\s*([\d.]+)\s*\]", r), re.search(r'"label"\s*:\s*"([^"]*)', r)
    H, W = rgb.shape[:2]
    b = [float(v) * s / 1000 for v, s in zip(n.groups(), (W, H, W, H))] if n else None
    return (b if b and b[2] > b[0] + 2 and b[3] > b[1] + 2 else None), (w.group(1) if w else r[:60]), time.time() - t


if __name__ == "__main__":
    from vision_front import Front, _box_iou
    p = argparse.ArgumentParser()
    p.add_argument("dirs", nargs="+")
    p.add_argument("--q", type=int, nargs="+", default=[0])
    p.add_argument("--every", type=int, default=1)
    p.add_argument("--out", required=True)
    a = p.parse_args()
    F, big = Front(), {}

    def iou(m, g):
        return round(float((m & g).sum() / max((m | g).sum(), 1)), 3)
    with open(a.out, "w") as out:
        for d in a.dirs:
            R = []
            for r in list(map(json.loads, open(f"{d}/rows.jsonl")))[::a.every]:
                z = np.load(f"{d}/{r['i']}.npz")
                im, g, t = z["left"], z["obj_l"], z["table"] if "table" in z else None
                o = F(im, "", t)
                r.update(dir=d, now=iou(o["obj"], g), now_word=o["word"])
                for q in a.q:
                    b, w, s = ask(im, Q[q])
                    r[f"q{q}"] = dict(iou=iou(F.object_mask(im, b, t), g) if b else 0.0, box=round(_box_iou(g, b), 3) if b else 0.0, xyxy=b, label=w, s=round(s, 2))
                R.append(r)
                out.write(json.dumps(r) + "\n")
                out.flush()
            print(d.split("/")[-1], len(R), "IoU > 0.8: now", sum(r["now"] > .8 for r in R),
                  *(f"| q{q} {sum(r[f'q{q}']['iou'] > .8 for r in R)} (box {sum(r[f'q{q}']['box'] > .8 for r in R)}), {np.median([r[f'q{q}']['s'] for r in R])} s" for q in a.q), flush=True)

#!/usr/bin/env python3
"""Can a local VLM (ollama) tell before a push round that the episode will fail? Offline, on the images of collect_learn.py --save-rgb.
Per image and question: logit P(Yes) - P(No) of the first answer token (no thinking), full image and a crop around the workspace.
  python tools/vlm_probe.py --glob 'results/isaac/learn_eval/round_confirm/*' --out results/isaac/learn_eval/vlm_probe.jsonl
Rounds: all of failed episodes, --n-ok sampled rounds of successful ones. Resumable. Images stay on this machine."""
import argparse
import base64
import glob
import io
import json
import os
import random
import sys

from PIL import Image

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isaac"))
from vlm_alarm import QUESTIONS, q_vars, yes_no  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--glob", required=True)
p.add_argument("--out", required=True)
p.add_argument("--model", default="qwen3-vl:4b")
p.add_argument("--n-ok", type=int, default=900)
p.add_argument("--suffix", default="", help="'_near' for the second view of --clear runs")
a = p.parse_args()
def b64(im):
    f = io.BytesIO()
    im.save(f, "PNG")
    return base64.b64encode(f.getvalue()).decode()


items = []
for d in sorted(glob.glob(a.glob)):
    if not os.path.exists(os.path.join(d, "rows.jsonl")):
        continue
    for line in open(os.path.join(d, "rows.jsonl")):
        r = json.loads(line)
        for k in range(1, len(r.get("over_log") or [])):
            f = os.path.join(d, "rgb", f"{r['seed']}_{r['thickness_mm']:.1f}_{k}{a.suffix}.jpg")
            if os.path.exists(f):
                items.append((f, k, r))
ok = [x for x in items if x[2]["success"]]
items = [x for x in items if not x[2]["success"]] + random.Random(0).sample(ok, min(a.n_ok, len(ok)))
random.Random(1).shuffle(items)
done = {json.loads(l)["file"] for l in open(a.out)} if os.path.exists(a.out) else set()
print(f"{len(items)} rounds, {sum(not x[2]['success'] for x in items)} of failed episodes, {len(done)} done", flush=True)
with open(a.out, "a") as out:
    for f, k, r in items:
        if f in done:
            continue
        im = Image.open(f).convert("RGB")
        w, h = im.size
        ims = {"full": b64(im), "crop": b64(im.crop((int(.34 * w), int(.2 * h), int(.72 * w), int(.77 * h))).resize((640, 720)))}
        A = r["a_rounds"][k]
        fmt = q_vars(r["over_log"][k], r["over_log"][k - 1], A)
        s, t = {}, []
        for v, im64 in ims.items():
            for n, q in QUESTIONS.items():
                s[f"{v}:{n}"], dt = yes_no(im64, q.format(**fmt), a.model)
                t.append(round(dt, 3))
        true = (r.get("round_true") or [None] * k)[k - 1]
        out.write(json.dumps(dict(file=f, k=k, seed=r["seed"], pool=r["pool"], t=r["thickness_mm"], asset=r["asset"], success=r["success"],
                                  result=r["result"], n_rounds=len(r["over_log"]), true=true, scores=s, lat=t)) + "\n")
        out.flush()

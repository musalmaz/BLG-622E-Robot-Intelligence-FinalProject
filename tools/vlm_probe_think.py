#!/usr/bin/env python3
"""Slow variant of tools/vlm_probe.py: the VLM reasons before answering. Last round of every failed episode + as many successful ones.
  python tools/vlm_probe_think.py <vlm_probe.jsonl> <out.jsonl>"""
import base64
import io
import json
import random
import sys
import time
import urllib.request

import numpy as np
from PIL import Image

R = [r for r in map(json.loads, open(sys.argv[1])) if r["k"] == r["n_rounds"] - 1]
bad = [r for r in R if not r["success"]]
R = bad + random.Random(0).sample([r for r in R if r["success"]], len(bad))
random.Random(1).shuffle(R)
Q = ("A robot hand pushes a thin flat object lying on a brown wooden table to the left until it sticks out about 2 cm over the left table "
     "edge, then pinches it there. The floor is blue. Image: the state between two pushes. Where is the object relative to the table edge, "
     "is it still lying on the table, and is it about to fall? Think briefly. Then answer with JSON only: "
     '{"on_table": true or false, "will_fail": true or false}')
out = []
with open(sys.argv[2], "w") as fo:
    for r in R:
        im = Image.open(r["file"]).convert("RGB")
        w, h = im.size
        f = io.BytesIO()
        im.crop((int(.34 * w), int(.2 * h), int(.72 * w), int(.77 * h))).resize((640, 720)).save(f, "PNG")
        body = dict(model="qwen3-vl:4b", stream=False, think=True, keep_alive="10m", options=dict(temperature=0, num_predict=2500),
                    messages=[dict(role="user", content=Q, images=[base64.b64encode(f.getvalue()).decode()])])
        t = time.time()
        m = json.load(urllib.request.urlopen(urllib.request.Request("http://localhost:11434/api/chat", json.dumps(body).encode()), timeout=300))
        c = m["message"]["content"]
        try:
            j = json.loads(c[c.index("{"):c.rindex("}") + 1])
        except ValueError:
            j = None
        out.append(dict(file=r["file"], success=r["success"], result=r["result"], ans=j, lat=time.time() - t, done=m.get("done_reason")))
        fo.write(json.dumps(out[-1]) + "\n")
        fo.flush()
for key, bad_val in (("on_table", False), ("will_fail", True)):
    for s in (False, True):
        g = [o for o in out if o["success"] == s]
        v = [o for o in g if isinstance(o["ans"], dict)]
        print(f"{key}={bad_val}: {'success' if s else 'failed '} episodes {sum(o['ans'].get(key) is bad_val for o in v)}/{len(v)} (no valid answer {len(g) - len(v)})")
L = [o["lat"] for o in out]
print(f"latency median {np.median(L):.1f} s, p95 {np.percentile(L, 95):.1f} s")

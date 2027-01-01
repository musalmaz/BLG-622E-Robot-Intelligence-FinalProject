#!/usr/bin/env python3
"""Local vision server for isaac/vision_client.py (the models need another transformers version than Isaac Sim's Python).
  ~/musa_work/robometer/env/bin/python tools/vision_server.py [--port 18765] [--vlm-device cpu]
POST /seg: raw uint8 HxWx3 (+ packed bits HxW: the table top), headers X-Shape "H,W", X-Mode, X-Track "<episode>/<camera>" -> npz(ids 0 none 1 object 2 fixture, cls, word, score); POST /cloth, /select: npz(rgb, mask) -> json."""
import argparse
import collections
import io
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import vlm_locate
import vlm_select
from vision_front import Front, Material

p = argparse.ArgumentParser()
p.add_argument("--port", type=int, default=18765)
p.add_argument("--vlm-device", default="cpu")
p.add_argument("--locate-gpu", action="store_true", help="the ollama VLM (skill choice, and the object with X-Locate: vlm) on the GPU")
a = p.parse_args()
F, M = Front(), Material(a.vlm_device)
lock, vlock = threading.Lock(), threading.Lock()
SES = collections.OrderedDict()                     # (episode id, camera) -> video session of the tracked object


def segment(rgb, mode, key, table=None, locate="", command=""):
    if key and key in SES:
        m, s = F.track(rgb, SES[key])
        return dict(cls="object", word="tracked", score=s, obj=m, fix=None)
    o = F(rgb, mode, table, (lambda im: vlm_locate.ask(im, vlm_locate.told(command) + vlm_locate.Q[2], gpu=a.locate_gpu)) if locate else None,
          (lambda im: vlm_locate.scene(im, gpu=a.locate_gpu, command=command)) if locate == "scene" else None)
    if key and o["cls"] == "object" and o["obj"].sum() > 50:
        SES[key] = F.start(rgb, o["obj"])
        while len(SES) > 8:                         # 3 simulators x 2 cameras, and a spare episode
            SES.popitem(last=False)
    return o


class H(BaseHTTPRequestHandler):
    def do_POST(self):
        raw, t = self.rfile.read(int(self.headers["Content-Length"])), time.time()
        if self.path == "/seg":
            h, w = map(int, self.headers["X-Shape"].split(","))
            im, rest = np.frombuffer(raw[:h * w * 3], np.uint8).reshape(h, w, 3).copy(), np.frombuffer(raw[h * w * 3:], np.uint8)
            table = np.unpackbits(rest)[:h * w].reshape(h, w).astype(bool) if len(rest) else None
            with lock:
                o = segment(im, self.headers.get("X-Mode", ""), self.headers.get("X-Track", ""), table, self.headers.get("X-Locate", ""), self.headers.get("X-Command", ""))
            ids = np.zeros((h, w), np.uint8)
            if o["fix"] is not None:
                ids[o["fix"]] = 2
            ids[o["obj"]] = 1
            b = io.BytesIO()
            np.savez_compressed(b, ids=ids, cls=o["cls"], word=str(o["word"]), score=o["score"])
            out = b.getvalue()
        elif self.path == "/select":
            z = np.load(io.BytesIO(raw))
            ys, xs = np.nonzero(z["mask"])
            p, s = vlm_select.choose(z["rgb"], vlm_select.BEST, [xs.min(), ys.min(), xs.max() + 1, ys.max() + 1], gpu=a.locate_gpu, command=self.headers.get("X-Command", ""))
            out = json.dumps(dict(p=p, s=s)).encode()
        else:
            z = np.load(io.BytesIO(raw))
            with vlock:
                out = json.dumps(dict(margin=M.is_cloth(z["rgb"], z["mask"]), s=time.time() - t)).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)

    def log_message(self, *x):
        pass


print("ready", flush=True)
ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()

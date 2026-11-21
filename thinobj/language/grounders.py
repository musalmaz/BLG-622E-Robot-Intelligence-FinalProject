"""Phase 10: grounders: (command, measured objects, marked image) -> display id of the object to pick up, or None (refuse).

  random    uniform over the objects (no language)
  parser    fixed vocabulary: canonical nouns -> measured class, canonical colour words -> measured colour; ties and unknown words
            -> random among the remaining candidates (seeded)
  vlm       a local vision-language model (Ollama) gets the marked image, the measured object list and the command
  oracle    the true target
Every grounder sees the same measured object list (scene_objects.describe); only the VLM also sees the image."""
from __future__ import annotations

import base64
import hashlib
import json
import re
import time
import urllib.request
from pathlib import Path

import numpy as np

from .scene_objects import describe

NOUN_CLASS = {"book": "large_rect", "pen": "rod", "coin": "small_disk", "card": "small_rect", "plate": "dish"}
COLOR_WORDS = ("red", "blue", "green", "yellow", "purple", "orange")


def _rng(key):
    return np.random.default_rng(int(hashlib.sha256(str(key).encode()).hexdigest()[:8], 16))


class RandomGrounder:
    name = "random"

    def ground(self, command, objs, image=None, key=0):
        return objs[int(_rng(("random", key)).integers(len(objs)))]["id"]


class ParserGrounder:
    name = "parser"

    def ground(self, command, objs, image=None, key=0):
        words = re.findall(r"[a-z]+", command.lower())
        cands = list(objs)
        nouns = [NOUN_CLASS[w] for w in words if w in NOUN_CLASS]
        if nouns:
            c2 = [o for o in cands if o["cls"] == nouns[-1]]
            cands = c2 or cands
        colors = [w for w in words if w in COLOR_WORDS]
        if colors:
            c2 = [o for o in cands if o["color"] == colors[-1]]
            cands = c2 or cands
        return cands[int(_rng(("parser", key)).integers(len(cands)))]["id"]


class OracleGrounder:
    name = "oracle"

    def ground(self, command, objs, image=None, key=0):
        return next(o["id"] for o in objs if o["truth"]["target"])


SYSTEM = """You control a robot arm that picks up one object from a table. The user gives a command. The objects on the table are listed
with their measured shape, size and colour, and they are marked with the same numbers in the image (a white numbered tag next to each
object). Decide which single object the user means. Answer only with JSON: {"object": <id number>, "reason": "<one short sentence>"}"""


class VLMGrounder:
    def __init__(self, model="gemma3:latest", use_image=True, url="http://localhost:11434", gpu_layers=0, timeout=900,
                 cache_dir="results/faz10/grounder_cache", retries=3, reload_every=10):
        self.model, self.use_image, self.url, self.gpu_layers, self.timeout = model, use_image, url, gpu_layers, timeout
        self.name = f"vlm:{model}" + ("" if use_image else ":text")
        self.cache = Path(cache_dir)
        self.cache.mkdir(parents=True, exist_ok=True)
        self.stats = dict(calls=0, cached=0, invalid=0, errors=0)
        self.retries, self.reload_every = retries, reload_every

    def _unload(self):
        try:
            body = json.dumps(dict(model=self.model, keep_alive=0)).encode()
            req = urllib.request.Request(f"{self.url}/api/generate", data=body, headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=60).read()
        except Exception as ex:
            print(f"  VLM unload failed: {ex!r}"[:200], flush=True)

    def raw(self, command, objs, image=None):
        text = f"Objects:\n{describe(objs)}\n\nCommand: \"{command}\""
        img = Path(image).read_bytes() if (self.use_image and image and Path(image).exists()) else None
        key = hashlib.sha256(json.dumps([self.model, SYSTEM, text], sort_keys=True).encode() + (img or b"")).hexdigest()[:24]
        cf = self.cache / f"{key}.json"
        if cf.exists():
            self.stats["cached"] += 1
            return json.loads(cf.read_text())["raw"]
        msg = {"role": "user", "content": text}
        if img:
            msg["images"] = [base64.b64encode(img).decode()]
        body = json.dumps(dict(model=self.model, stream=False, format="json", keep_alive="30m",
                               options={"temperature": 0.0, "num_predict": 120, "num_gpu": self.gpu_layers, "num_ctx": 2048},
                               messages=[{"role": "system", "content": SYSTEM}, msg])).encode()
        raw = None
        for attempt in range(self.retries + 1):
            t0 = time.time()
            try:
                req = urllib.request.Request(f"{self.url}/api/chat", data=body, headers={"Content-Type": "application/json"})
                with urllib.request.urlopen(req, timeout=self.timeout) as r:
                    raw = json.loads(r.read())["message"]["content"]
                break
            except Exception as ex:
                print(f"  VLM error ({self.model}, attempt {attempt + 1}): {repr(ex)[:300]}", flush=True)
                time.sleep(30 * (attempt + 1))
        if raw is None:
            self.stats["errors"] += 1
            return None
        self.stats["calls"] += 1
        if self.reload_every and self.stats["calls"] % self.reload_every == 0:
            self._unload()                                        # the CPU runner leaks memory per image call (9.7)
        cf.write_text(json.dumps(dict(raw=raw, latency_s=time.time() - t0, model=self.model, prompt=text)))
        return raw

    def ground(self, command, objs, image=None, key=0):
        raw = self.raw(command, objs, image)
        if raw is None:
            return "error"
        try:
            v = json.loads(raw).get("object")
            v = int(v) if v is not None and str(v).strip().lstrip("#").isdigit() else int(re.findall(r"\d+", str(v))[0])
        except Exception:
            v = None
        if v not in {o["id"] for o in objs}:
            self.stats["invalid"] += 1
            return None
        return v

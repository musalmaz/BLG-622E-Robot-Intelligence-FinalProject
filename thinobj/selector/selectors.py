"""Phase 9.7: skill selectors. Each maps one scene (measured features, applicability of every skill, scene image) to a skill name or None
(= report the task infeasible). Evaluated offline on the scene x skill matrix (tools/faz9_selectors.py).

  rule      fixed priority among the applicable skills (formulation §3: A > rim lift > B > D > C)
  random    uniform among the applicable skills (seeded)
  lr        logistic regression per skill, P(success | features), argmax among the applicable (or all executable) skills
  vlm       a local vision-language model (Ollama) chooses from a candidate list: the applicable skills (filtered) or all skills
            (unfiltered: shows what the applicability filter prevents)
  oracle    a skill that succeeded on this very scene in the matrix (upper bound)"""
from __future__ import annotations

import base64
import hashlib
import json
import time
import urllib.request
from pathlib import Path

import numpy as np

SHAPES = ("box", "disk", "pen", "plate")


def feature_vector(f: dict) -> np.ndarray:
    """SceneFeatures dict -> numeric vector (mm for lengths)."""
    ex = f.get("extra", {}) or {}
    return np.array([f["h_e"] * 1e3, f["L"] * 1e3, f["W"] * 1e3, f["t"] * 1e3, f["d_edge"] * 1e3, f["back_extent"] * 1e3,
                     float(f["cross_section"] == "cylinder"), float(f["pose"] == "upright"), float(bool(f.get("edge_blocked"))),
                     float("holder" in ex), float(bool(f.get("walls")) and "holder" not in ex)]
                    + [float(f["shape"] == s) for s in SHAPES])


class RuleSelector:
    name = "rule"

    def __init__(self, order=None):
        from ..skills import PRIORITY
        self.order = order or PRIORITY

    def select(self, f, app, image=None, candidates=None):
        for n in self.order:
            if n in app and app[n]["ok"]:
                return n
        return None


class RandomSelector:
    name = "random"

    def __init__(self, seed=0):
        self.seed = seed

    def select(self, f, app, image=None, candidates=None, key=0):
        ok = sorted(n for n, a in app.items() if a["ok"])
        if not ok:
            return None
        return ok[int(np.random.default_rng([self.seed, key]).integers(len(ok)))]


class LRSelector:
    """One logistic regression per skill on the matrix rows where that skill was run; `filtered`: only among applicable skills."""
    name = "lr"

    def __init__(self, filtered=True, threshold=0.5):
        self.filtered, self.threshold, self.models = filtered, threshold, {}

    def fit(self, rows_by_skill: dict):
        from sklearn.linear_model import LogisticRegression
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import StandardScaler
        for sk, rows in rows_by_skill.items():
            X = np.array([feature_vector(r["features"]) for r in rows])
            y = np.array([bool(r["success"]) for r in rows])
            if len(set(y)) < 2:                              # always / never succeeded in the training data
                self.models[sk] = float(y.mean()) if len(y) else 0.0
            else:
                self.models[sk] = make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000)).fit(X, y)
        return self

    def prob(self, sk, f):
        m = self.models.get(sk)
        if m is None:
            return 0.0
        if isinstance(m, float):
            return m
        return float(m.predict_proba(feature_vector(f)[None])[0, 1])

    def select(self, f, app, image=None, candidates=None):
        cands = [n for n, a in app.items() if a["ok"]] if self.filtered else list(candidates or app)
        if not cands:
            return None
        best = max(cands, key=lambda n: self.prob(n, f))
        return best if self.prob(best, f) >= self.threshold else None


SYSTEM = """You are the skill selector of a robot arm with a parallel-jaw gripper (Franka Panda). It must pick up ONE thin object from the
scene. Choose exactly one skill from the candidate list, or "none" when no candidate can work (the task is then reported infeasible).
Skills:
{lib}
Use the image (what kind of place the object is in: open table, plate, pen holder, drawer) and the measurements (mm).
Answer only with JSON: {{"skill": "<a candidate name or none>", "reason": "<one short sentence>"}}"""


class VLMSelector:
    name = "vlm"

    def __init__(self, model="gemma3:latest", filtered=True, use_image=True, url="http://localhost:11434", gpu_layers=0, timeout=900,
                 cache_dir="results/faz9/selector_cache", retries=3, reload_every=10):
        from ..skills import make_skills
        self.skills = make_skills()
        self.model, self.filtered, self.use_image, self.url, self.gpu_layers, self.timeout = model, filtered, use_image, url, gpu_layers, timeout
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

    def _prompt(self, f, cands):
        ex = f.get("extra", {}) or {}
        meas = {"object_shape": f["shape"], "cross_section": f["cross_section"], "pose": f["pose"],
                "reachable_edge_height_mm": round(f["h_e"] * 1e3, 1), "length_mm": round(f["L"] * 1e3, 1),
                "width_mm": round(f["W"] * 1e3, 1), "thickness_mm": round(f["t"] * 1e3, 1),
                "distance_to_free_table_edge_mm": round(f["d_edge"] * 1e3, 1), "path_to_table_edge_blocked": bool(f.get("edge_blocked")),
                "in_a_holder": "holder" in ex, "walls_around": len(f.get("walls") or [])}
        return "Measurements:\n" + json.dumps(meas) + "\nCandidates: " + ", ".join(cands + ["none"])

    def select(self, f, app, image=None, candidates=None):
        cands = [n for n, a in app.items() if a["ok"]] if self.filtered else list(candidates or self.skills)
        if self.filtered and not cands:
            return None                                          # nothing applicable: no need to ask
        lib = "\n".join(f"- {n}: {self.skills[n].description}" for n in self.skills)
        system, text = SYSTEM.format(lib=lib), self._prompt(f, cands)
        img = Path(image).read_bytes() if (self.use_image and image and Path(image).exists()) else None
        key = hashlib.sha256(json.dumps([self.model, system, text], sort_keys=True).encode() + (img or b"")).hexdigest()[:24]
        cf = self.cache / f"{key}.json"
        if cf.exists():
            self.stats["cached"] += 1
            raw = json.loads(cf.read_text())["raw"]
        else:
            msg = {"role": "user", "content": text}
            if img:
                msg["images"] = [base64.b64encode(img).decode()]
            body = json.dumps(dict(model=self.model, stream=False, format="json", keep_alive="30m",
                                   options={"temperature": 0.0, "num_predict": 120, "num_gpu": self.gpu_layers, "num_ctx": 2048},
                                   messages=[{"role": "system", "content": system}, msg])).encode()
            raw = None
            for attempt in range(self.retries + 1):              # the Ollama runner can die (e.g. out of memory) and come back
                t0 = time.time()
                try:
                    req = urllib.request.Request(f"{self.url}/api/chat", data=body, headers={"Content-Type": "application/json"})
                    with urllib.request.urlopen(req, timeout=self.timeout) as r:
                        raw = json.loads(r.read())["message"]["content"]
                    break
                except Exception as ex:
                    self.last_error = repr(ex)[:300]
                    print(f"  VLM error ({self.model}, attempt {attempt + 1}): {self.last_error}", flush=True)
                    time.sleep(30 * (attempt + 1))
            if self.reload_every and raw is not None and (self.stats["calls"] + 1) % self.reload_every == 0:
                self._unload()                                    # the CPU runner leaks memory per image call (gemma3: ~300 MB)
            if raw is None:
                self.stats["errors"] += 1
                return RuleSelector().select(f, app)              # fall back (counted; the result is not a VLM decision)
            self.stats["calls"] += 1
            cf.write_text(json.dumps(dict(raw=raw, latency_s=time.time() - t0, model=self.model, prompt=text)))
        try:
            s = str(json.loads(raw).get("skill", "")).strip()
        except Exception:
            s = ""
        if s == "none":
            return None
        if s not in cands:
            self.stats["invalid"] += 1
            return RuleSelector().select(f, app) if self.filtered else s if s in self.skills else None
        return s

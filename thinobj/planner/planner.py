"""Faz 7: ust seviye planlayici. Kural tabanli (RulePlanner) ve VLM tabanli (VLMPlanner), ayni arayuz.

Girdi (SceneInfo): olculen kalinlik + belirsizlik, sekil, boyut, kenar mesafesi, son hata turu, onceki denemeler (+ istege bagli goruntu).
Cikti (Plan): sabit JSON semasi {"strategy": <kutuphane adi>, "reason": <kisa metin>}. Gecersiz / hatali / zaman asimi -> kural planlayiciya duser.
VLM yalniz kutuphanedeki stratejilerden birini secebilir; yeni beceri uretemez (docs/faz7_notlar.md)."""
from __future__ import annotations

import base64
import hashlib
import json
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .strategies import DESCRIPTIONS, FRAC_MAX, FRAC_MIN, STRATEGY_PRESETS, frac_name, is_valid

NAMES = list(STRATEGY_PRESETS)
FAILURES = ("none", "no_contact", "overshoot", "miss", "grasp_fail")


@dataclass
class SceneInfo:
    thickness_mm: float
    sigma_mm: float
    shape: str                     # box | disk
    size_mm: list                  # box: [half_x, half_y]; disk: [radius]
    edge_dist_mm: float            # nesne merkezi - masa kenari
    last_failure: str = "none"     # none | no_contact | overshoot | miss | grasp_fail
    tried: list = field(default_factory=list)   # onceki stratejiler (sirayla)

    def prompt_dict(self):
        d = asdict(self)
        for k in ("thickness_mm", "sigma_mm", "edge_dist_mm"):
            d[k] = round(d[k], 2)
        d["size_mm"] = [round(x, 1) for x in d["size_mm"]]
        return d


@dataclass
class Plan:
    strategy: str
    reason: str = ""
    source: str = "rule"           # rule | vlm | fallback
    latency_s: float = 0.0
    valid: bool = True
    raw: str = ""


class RulePlanner:
    """Sekil duyarli kural (Faz 7 oracle taramasindan, docs/faz7_notlar.md): kutu -> shallow (deep 5-10 mm'de coker);
    disk -> mid (ince diskte shallow yetmez, deep kalinda coker)."""
    name = "rule"

    def __init__(self, by_shape=None, mode="library", thin_mm=3.5, frac_thin=0.6, frac_thick=0.5):
        self.by_shape = by_shape if by_shape is not None else {"box": "slide_pinch_shallow", "disk": "slide_pinch_mid"}   # {} = no shape knowledge
        self.mode, self.thin_mm, self.frac_thin, self.frac_thick = mode, thin_mm, frac_thin, frac_thick

    def plan(self, info: SceneInfo, image_png: bytes | None = None) -> Plan:
        t0 = time.perf_counter()
        if self.mode == "frac":                          # surekli mod: ince -> daha cok tasma (kavrama derinligi), kalin -> daha az (agirlik merkezi)
            if not info.tried:
                x = self.frac_thin if info.thickness_mm < self.thin_mm else self.frac_thick
            else:
                last = float(info.tried[-1][5:]) if info.tried[-1].startswith("frac_") else 0.5
                x = last - 0.1 if info.last_failure == "overshoot" else last + 0.1
            return Plan(frac_name(x), "thickness/CoM rule" if not info.tried else f"replan after {info.last_failure}", "rule",
                        time.perf_counter() - t0)
        if not info.tried:
            name = self.by_shape.get(info.shape, "slide_pinch_mid")
        else:
            # yeniden planlama: asiri itme -> daha sig; diger hatalar -> daha derin; daha once denenmeyeni sec
            order = NAMES                                  # shallow, mid, deep
            cur = info.tried[-1]
            i = order.index(cur)
            step = -1 if info.last_failure == "overshoot" else +1
            cand = [order[j] for j in (i + step, i - step, i) if 0 <= j < len(order)]
            name = next((c for c in cand if c not in info.tried), cand[0])
        return Plan(name, "shape rule" if not info.tried else f"replan after {info.last_failure}", "rule",
                    time.perf_counter() - t0)


SYSTEM = """You are the high-level planner of a Panda robot arm that picks up thin flat objects (books, magazines, photo albums, discs; 2-10 mm thick) lying on a table, near the +y table edge. The low-level controller is fixed: it pushes the object so that part of it overhangs the table edge, then pinches the overhanging part with the gripper, lifts and holds it. You only choose HOW FAR to push the object past the edge, by picking one strategy from the library below.

Strategy library:
{lib}

Physics hints: the gripper needs enough overhang to get a pad under/around the object, and very thin objects give little to grip. Pushing too far moves the centre of mass past the table edge and the object falls to the floor (unrecoverable). Thick, heavy objects reach that point sooner. Perception measurements are noisy: sigma_mm is the 1-sigma uncertainty of thickness_mm.

You get the measured scene as JSON (and optionally an image). `last_failure` and `tried` are set when you are asked to re-plan after a failed attempt: then pick a different strategy unless you have a clear reason not to.

Reply with ONLY a JSON object, no markdown: {{"strategy": "<one of the names>", "reason": "<one short sentence>"}}"""


SYSTEM_FRAC = """You are the high-level planner of a Panda robot arm that picks up thin flat objects (books, magazines, photo albums, discs; 2-10 mm thick) lying on a table, near the +y table edge. The low-level controller is fixed: it pushes the object toward the table edge until a target part of it overhangs the edge, then pinches the overhanging part with the gripper, lifts and holds it. You only choose the push target: overhang_frac, a number in [{lo}, {hi}]. The overhang target is overhang_frac times the distance from the object's centre to its far edge, and it is capped so that the centre of mass stays on the table.

Trade-off: (1) the gripper pads need enough overhang to get a grip, and thinner objects are harder to pinch, so they need a larger overhang_frac; (2) pushing too far moves the centre of mass past the table edge and the object falls to the floor (unrecoverable), and thicker, heavier objects are more likely to be pushed too far, so they need a smaller overhang_frac. Perception measurements are noisy: sigma_mm is the 1-sigma uncertainty of thickness_mm.

You get the measured scene as JSON (and optionally an image). `last_failure` and `tried` are set when you are asked to re-plan after a failed attempt (tried lists previous choices as frac_<value>): then change the value in the direction that addresses the failure.

Reply with ONLY a JSON object, no markdown: {{"overhang_frac": <number>, "reason": "<one short sentence>"}}"""


def system_prompt(mode="library"):
    if mode == "frac":
        return SYSTEM_FRAC.format(lo=FRAC_MIN, hi=FRAC_MAX)
    return SYSTEM.format(lib="\n".join(f"- {n}: {DESCRIPTIONS[n]}" for n in NAMES))


def parse_plan(text: str):
    """JSON semasini dogrular. Doner: (strategy, reason) ya da None."""
    s = text.strip()
    if s.startswith("```"):
        s = s.strip("`")
        s = s[s.find("{"):]
    i, j = s.find("{"), s.rfind("}")
    if i < 0 or j < i:
        return None
    try:
        d = json.loads(s[i:j + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(d, dict):
        return None
    if "overhang_frac" in d:                                   # surekli mod
        try:
            x = float(d["overhang_frac"])
        except (TypeError, ValueError):
            return None
        if not (x == x) or not (FRAC_MIN <= x <= FRAC_MAX):    # NaN veya aralik disi -> gecersiz (sessizce kirpmayiz)
            return None
        return frac_name(x), str(d.get("reason", ""))[:300]
    if d.get("strategy") not in STRATEGY_PRESETS:
        return None
    return d["strategy"], str(d.get("reason", ""))[:300]


class VLMPlanner:
    """Anthropic Messages API uzerinden. `client` verilirse (test / sahte) o kullanilir. Yanitlar diske onbelleklenir
    (ayni girdi -> ayni yanit; tekrarlanabilirlik ve maliyet). Gecersiz cikti / API hatasi -> `fallback` planlayici."""
    name = "vlm"

    def __init__(self, model="claude-sonnet-5-5", use_image=True, fallback=None, client=None, cache_dir="results/faz7/vlm_cache",
                 timeout=30.0, max_tokens=200, temperature=0.0, backend="anthropic", ollama_url="http://localhost:11434",
                 ollama_gpu_layers=None, mode="library"):
        self.mode = mode
        self.model, self.use_image, self.timeout, self.max_tokens, self.temperature = model, use_image, timeout, max_tokens, temperature
        self.backend, self.ollama_url, self.ollama_gpu_layers = backend, ollama_url, ollama_gpu_layers
        self.fallback = fallback or RulePlanner(mode=mode)
        self.cache = Path(cache_dir) if cache_dir else None
        if self.cache:
            self.cache.mkdir(parents=True, exist_ok=True)
        self._client = client
        self.stats = dict(calls=0, cached=0, invalid=0, errors=0)

    def _get_client(self):
        if self._client is None:
            import anthropic                         # ANTHROPIC_API_KEY ortam degiskeni
            self._client = anthropic.Anthropic(timeout=self.timeout, max_retries=1)
        return self._client

    def _complete(self, info, image_png):
        """Modelden ham metin yaniti ister (backend: anthropic | ollama)."""
        text = "Scene measurements:\n" + json.dumps(info.prompt_dict())
        img = image_png if (self.use_image and image_png) else None
        if self.backend == "ollama":
            import urllib.request                             # yerel Ollama sunucusu, API anahtari gerekmez
            msg = {"role": "user", "content": text}
            if img:
                msg["images"] = [base64.b64encode(img).decode()]
            opts = {"temperature": self.temperature, "num_predict": self.max_tokens}
            if self.ollama_gpu_layers is not None:
                opts["num_gpu"] = self.ollama_gpu_layers      # 0 = yalniz CPU (simulasyon GPU'yu kullanirken)
            body = json.dumps(dict(model=self.model, stream=False, format="json", options=opts, keep_alive="30m",
                                   messages=[{"role": "system", "content": system_prompt(self.mode)}, msg])).encode()
            req = urllib.request.Request(f"{self.ollama_url}/api/chat", data=body, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                return json.loads(r.read())["message"]["content"]
        content = []
        if img:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": base64.b64encode(img).decode()}})
        content.append({"type": "text", "text": text})
        r = self._get_client().messages.create(model=self.model, max_tokens=self.max_tokens, temperature=self.temperature,
                                               system=system_prompt(self.mode), messages=[{"role": "user", "content": content}])
        return "".join(b.text for b in r.content if getattr(b, "type", "") == "text")

    def _key(self, info, image_png):
        h = hashlib.sha256()
        h.update(json.dumps([self.backend, self.mode, self.model, self.use_image, self.temperature, info.prompt_dict()], sort_keys=True).encode())
        if self.use_image and image_png:
            h.update(image_png)
        return h.hexdigest()[:32]

    def plan(self, info: SceneInfo, image_png: bytes | None = None) -> Plan:
        key = self._key(info, image_png)
        cf = self.cache / f"{key}.json" if self.cache else None
        if cf is not None and cf.exists():
            d = json.loads(cf.read_text())
            self.stats["cached"] += 1
            raw, lat = d["raw"], d["latency_s"]
        else:
            t0 = time.perf_counter()
            try:
                raw = self._complete(info, image_png)
            except Exception as e:                      # ag, anahtar, kota, zaman asimi...
                self.stats["errors"] += 1
                p = self.fallback.plan(info, image_png)
                return Plan(p.strategy, f"fallback after API error: {type(e).__name__}", "fallback", time.perf_counter() - t0, False)
            lat = time.perf_counter() - t0
            self.stats["calls"] += 1
            if cf is not None:
                cf.write_text(json.dumps(dict(raw=raw, latency_s=lat, model=self.model)))
        parsed = parse_plan(raw)
        if parsed is None:
            self.stats["invalid"] += 1
            p = self.fallback.plan(info, image_png)
            return Plan(p.strategy, "fallback after invalid VLM output", "fallback", lat, False, raw)
        return Plan(parsed[0], parsed[1], "vlm", lat, True, raw)


def make_planner(cfg):
    kind = cfg.ablation.planner
    pc = cfg.planner
    if kind == "rule":
        return RulePlanner(mode=pc.mode)
    return VLMPlanner(model=pc.model, use_image=pc.use_image, cache_dir=pc.cache_dir, timeout=pc.timeout, backend=pc.backend, mode=pc.mode,
                      ollama_gpu_layers=pc.ollama_gpu_layers)

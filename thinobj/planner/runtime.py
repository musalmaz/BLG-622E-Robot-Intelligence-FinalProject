"""Faz 7: planlayiciyi yurutmeye baglar. Bolum basinda stratejiyi secer, kapali cevrim `replan` noktasinda yeniden sorar."""
from __future__ import annotations

import io

import numpy as np

from .planner import SceneInfo, make_planner
from .strategies import overrides
from ..config import _parse_override

CAMERA = "frontview"


def scene_image_png(env, width=512, height=384, camera=CAMERA) -> bytes:
    from PIL import Image
    img = env.sim.render(camera_name=camera, width=width, height=height)[::-1]
    buf = io.BytesIO()
    Image.fromarray(np.ascontiguousarray(img)).save(buf, format="PNG")
    return buf.getvalue()


def scene_info(ctx, last_failure="none", tried=()) -> SceneInfo:
    s = ctx.state()                                                # algi moduna gore (oracle | noisy_depth | stereo)
    return SceneInfo(thickness_mm=s.thickness * 1e3, sigma_mm=s.sigma_thickness * 1e3, shape=s.shape,
                     size_mm=[x * 1e3 for x in s.size], edge_dist_mm=(s.edge_y - s.pos[1]) * 1e3,
                     last_failure=last_failure, tried=list(tried))


def apply_strategy(cfg, name: str):
    """Strateji onayarlarini cfg.control'e uygular (primitifler her adimda cfg'den okur)."""
    for o in overrides(name):
        d = _parse_override(o)["control"]
        for k, v in d.items():
            setattr(cfg.control, k, v)


class Replanner:
    """Bolum boyunca planlayici durumu: secilen / denenen stratejiler, gecikmeler."""

    def __init__(self, ctx, planner=None):
        self.ctx = ctx
        self.planner = planner or make_planner(ctx.cfg)
        self.tried, self.plans = [], []

    def _ask(self, last_failure):
        info = scene_info(self.ctx, last_failure, self.tried)
        use_img = getattr(self.planner, "use_image", False)
        img = scene_image_png(self.ctx.env) if use_img else None
        p = self.planner.plan(info, img)
        self.tried.append(p.strategy)
        self.plans.append(dict(strategy=p.strategy, source=p.source, valid=p.valid, latency_s=p.latency_s, reason=p.reason,
                               last_failure=last_failure))
        apply_strategy(self.ctx.cfg, p.strategy)
        return p

    def initial(self):
        return self._ask("none")

    def replan(self, ftype):
        return self._ask(ftype) if self.ctx.cfg.planner.replan_on_failure else None

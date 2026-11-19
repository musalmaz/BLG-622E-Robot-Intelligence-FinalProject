"""Strateji durum makinesi: Yaklas -> It -> Hizalan -> Kapat -> Kaldir -> Tut, guvenlik oncelikli."""
from __future__ import annotations

from dataclasses import replace

import numpy as np

from . import primitives as P
from ..perception.depth import DepthCfg, PerceptionError, perceive_depth
from ..perception.state import oracle_state
from .safety import SafetyLayer

# strateji = (durum_adi, primitif) listesi (roadmap sirasi)
STRATEGIES = {
    "slide_pinch": [
        ("push", P.slide),          # Yaklas + It (kaydirma)
        ("align", P.align),         # Hizalan
        ("insert", P.insert),       # parmak sokma
        ("close", P.close),         # Kapat
        ("lift", P.lift),           # Kaldir
        ("hold", P.hold_grasp),     # Tut
    ],
}


class Ctx:
    def __init__(self, env, cfg, arm, obs, seed=None):
        self.env, self.cfg, self.arm, self.obs = env, cfg, arm, obs
        self.info: dict = {}
        self.rng = np.random.default_rng(cfg.seed if seed is None else seed)
        self._state = None
        self._full_px = None
        self.fresh = True                  # son state() olcumu kapanmasiz yeni bir goruntuden mi (True) yoksa kestirim mi

    def _perceive(self):
        pc = self.cfg.perception
        src = {"stereo": self.cfg.perception.stereo_method, "noisy_depth": "noisy"}[self.cfg.ablation.perception]
        return perceive_depth(self.env, DepthCfg(width=pc.width, height=pc.height, sigma_disp_px=pc.sigma_disp_px,
                                                 dropout=pc.dropout, source=src, stereo_block=pc.stereo_block,
                                                 stereo_mode=pc.stereo_mode, light=pc.light, cam_noise=pc.cam_noise,
                                                 glare=pc.glare, blur_px=pc.blur_px, mask_source=pc.mask_source,
                                                 seg_weights=pc.seg_weights), self.rng)

    def state(self, refresh: bool = True, pushing: bool = False):
        """Nesne durumu. ablation.perception = oracle | noisy_depth.

        noisy_depth: kol nesneyi kameradan kapatabilir (itme sirasinda maske 2300 -> <150 piksel). Maske ilk (kapanmasiz)
        gorunurlugun >= %90'i ise yeni tahmin kabul edilir; degilse son kabul edilen tahmin kullanilir. `pushing=True`
        iken kapali durumda nesnenin ittirici ile birlikte ilerledigi varsayilir (arka kenar = itici yuzu).
        refresh=False: yeniden algilamadan son tahmini (varsa itme kestirimiyle) dondurur."""
        mode = self.cfg.ablation.perception
        if mode == "oracle":
            self._state = oracle_state(self.env)
            self.fresh = True
            return self._state
        if mode not in ("noisy_depth", "stereo"):
            raise NotImplementedError(f"perception={mode}")
        if self.cfg.control.open_loop and self._state is not None:
            refresh = False                                  # open-loop baseline: one measurement at the start, never again
        if self._state is None or refresh:
            self.fresh = False
            try:
                for k in range(5 if self._state is None else 1):     # ilk olcumde yeniden dene (gecici parlama/gurultu)
                    try:
                        new = self._perceive()
                        break
                    except PerceptionError:
                        if k == 4 or self._state is not None:
                            raise
                if self._full_px is None:
                    self._full_px = new.extra["mask_px"]
                    self._state, self.fresh = new, True
                elif new.extra["mask_px"] >= 0.9 * self._full_px:
                    self._state, self.fresh = new, True
                else:
                    self.info["occluded_frames"] = self.info.get("occluded_frames", 0) + 1
            except PerceptionError:
                if self._state is None:
                    raise
                self.info["perception_fallbacks"] = self.info.get("perception_fallbacks", 0) + 1
        s = self._state
        if pushing:
            face = self.obs["robot0_eef_pos"][1] + self.cfg.perception.push_contact_gap
            shift = face - (s.pos[1] - s.back_extent())
            if shift > 0:                                   # itici nesneye degiyor: nesne onunla ilerler
                s = self._state = replace(s, pos=s.pos + np.array([0.0, shift, 0.0]))   # kalici
        return s


class StrategyFSM:
    """Her adimda: oncelik guvenlik > hata > ilerleme. Durum degisimlerini `on_event`e bildirir."""

    def __init__(self, ctx, strategy: str, on_event=lambda *a, **k: None):
        self.ctx = ctx
        # strategy: a name in STRATEGIES or (Phase 9) a skill's phase list [(name, primitive), ...]
        self.states = list(STRATEGIES[strategy] if isinstance(strategy, str) else strategy)
        self.on_event = on_event
        self.safety = SafetyLayer(ctx.cfg)
        self.idx = -1
        self.gen = None
        self.steps_in_state = 0
        self.done = False
        self.result = None          # success | fail:<neden> | safety:<neden>
        self.retreating = False
        self.on_fail = None         # callable(fsm, state_name, reason) -> bool; True = a correction installed a new generator
        self._advance()

    def jump(self, idx, pre=None):
        """Phase 6: continue from state `idx` (optionally after the motion generator `pre`)."""
        self.idx, self.steps_in_state = idx, 0
        fn = self.states[idx][1]

        def chain():
            if pre is not None:
                yield from pre
            return (yield from fn(self.ctx))
        self.gen = chain()
        self.on_event("state_enter", state=self.states[idx][0], recovery=True)

    def finish(self, result):
        self._finish(result)

    def _recover(self, name, reason):
        return bool(self.on_fail and not self.retreating and self.on_fail(self, name, reason))

    def _advance(self):
        self.idx += 1
        self.steps_in_state = 0
        if self.idx >= len(self.states):
            self.done, self.result = True, "success"
            self.on_event("fsm_done", result=self.result)
            return
        name, fn = self.states[self.idx]
        self.gen = fn(self.ctx)
        self.on_event("state_enter", state=name)

    def _finish(self, result):
        self.done, self.result = True, result
        self.on_event("fsm_done", result=result)

    def step(self):
        """Bir eylem dondurur (bitince None)."""
        if self.done:
            return None
        if not self.retreating:
            st = self.safety.check(self.ctx.env)
            if st.violated:
                self.on_event("safety", reason=st.reason, value=st.value, detail=st.detail, state=self.states[self.idx][0])
                self.retreating, self.gen = True, P.retreat(self.ctx)
                self.safety_reason = st.reason
        name = "retreat" if self.retreating else self.states[self.idx][0]
        while True:
            self.steps_in_state += 1
            if not self.retreating and self.steps_in_state > self.ctx.cfg.control.state_timeout * 3:
                if self._recover(name, f"{name}_timeout"):
                    if self.done:
                        return None
                    name = self.states[self.idx][0]
                    continue
                self._finish(f"fail:{name}_timeout")
                return None
            try:
                return next(self.gen)
            except PerceptionError:                      # ilk olcum hic alinamadi (onceki tahmin yok)
                self._finish("fail:perception")
                return None
            except StopIteration as e:
                ok = bool(e.value)
                if self.retreating:
                    self._finish(f"safety:{self.safety_reason}")
                    return None
                self.on_event("state_exit", state=name, ok=ok, **{k: v for k, v in self.ctx.info.items()
                                                                  if isinstance(v, (int, float, str, bool))})
                if not ok:
                    reason = self.ctx.info.pop("fail_reason", name)
                    if self._recover(name, reason):
                        if self.done:
                            return None
                        name = self.states[self.idx][0]
                        continue
                    self._finish(f"fail:{reason}")
                    return None
                self._advance()
                if self.done:
                    return None
                name = self.states[self.idx][0]

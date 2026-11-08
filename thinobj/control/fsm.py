"""Strateji durum makinesi: Yaklas -> It -> Hizalan -> Kapat -> Kaldir -> Tut, guvenlik oncelikli."""
from __future__ import annotations

from . import primitives as P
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
    def __init__(self, env, cfg, arm, obs):
        self.env, self.cfg, self.arm, self.obs = env, cfg, arm, obs
        self.info: dict = {}


class StrategyFSM:
    """Her adimda: oncelik guvenlik > hata > ilerleme. Durum degisimlerini `on_event`e bildirir."""

    def __init__(self, ctx, strategy: str, on_event=lambda *a, **k: None):
        self.ctx = ctx
        self.states = list(STRATEGIES[strategy])
        self.on_event = on_event
        self.safety = SafetyLayer(ctx.cfg)
        self.idx = -1
        self.gen = None
        self.steps_in_state = 0
        self.done = False
        self.result = None          # success | fail:<neden> | safety:<neden>
        self.retreating = False
        self._advance()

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
                self._finish(f"fail:{name}_timeout")
                return None
            try:
                return next(self.gen)
            except StopIteration as e:
                ok = bool(e.value)
                if self.retreating:
                    self._finish(f"safety:{self.safety_reason}")
                    return None
                self.on_event("state_exit", state=name, ok=ok, **{k: v for k, v in self.ctx.info.items()
                                                                  if isinstance(v, (int, float, str, bool))})
                if not ok:
                    self._finish(f"fail:{self.ctx.info.pop('fail_reason', name)}")
                    return None
                self._advance()
                if self.done:
                    return None
                name = self.states[self.idx][0]

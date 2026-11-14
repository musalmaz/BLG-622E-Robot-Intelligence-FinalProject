"""Phase 5: rule-based failure monitor (baseline). Causal, streaming, uses ONLY observable signals (X), no ground truth.

Rules (class ids as in dataset.CLASSES):
  no_contact : push phase; the pusher repeatedly goes from BEHIND the perceived object (eef_y < p_y - behind) to past its
               centre (eef_y > p_y + sweep) (= a sweep) while the perceived object position does not change
               (|p_y - ref| < moved): `n_sweeps` such sweeps in a row. One sweep alone is ambiguous: the perception
               refreshes with a lag after a successful push, so p_y is stale for about one stroke.
  overshoot  : push/align phase; the perception has not refreshed for `n_lost` steps in a row while the last estimate is
               valid = the object disappeared from the depth view (pushed over the edge / fell)
  miss       : close phase; gripper fully closed on (almost) nothing: grip_width < p_thick - miss_margin
  grasp_fail : lift/hold phase; the grasp is lost: grip_width < p_thick - gf_margin
Thresholds are fitted on the train split with a coarse grid (`fit`)."""
from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np

from ..data.signals import XI

PUSH, CLOSE = 0, 3


@dataclass
class RuleParams:
    behind: float = 0.03
    sweep: float = 0.012
    moved: float = 0.004
    n_sweeps: int = 2
    n_lost: int = 20
    miss_margin: float = 0.0015
    gf_margin: float = 0.0015


class RuleMonitor:
    def __init__(self, p: RuleParams | None = None):
        self.p = p or RuleParams()
        self.reset()

    def reset(self):
        self.was_behind = False
        self.py_ref = None
        self.sweeps = 0
        self.lost = 0

    def step(self, x) -> int:
        p = self.p
        ph = int(x[XI["phase"]])
        valid = x[XI["p_valid"]] > 0.5
        gw = x[XI["grip_width"]]
        self.lost = self.lost + 1 if (valid and ph <= 1 and x[XI["p_fresh"]] < 0.5) else 0
        if self.lost >= p.n_lost:
            return 2
        if ph == PUSH and valid:
            ey, py = x[XI["eef_y"]], x[XI["p_y"]]
            if self.py_ref is None or abs(py - self.py_ref) > p.moved:      # object moved (or first estimate): restart
                self.py_ref, self.sweeps, self.was_behind = py, 0, False
            if ey < self.py_ref - p.behind:
                self.was_behind = True
            elif self.was_behind and ey > self.py_ref + p.sweep:
                self.was_behind, self.sweeps = False, self.sweeps + 1
            if self.sweeps >= p.n_sweeps:
                return 1
        elif ph == CLOSE and valid and gw < x[XI["p_thick"]] - p.miss_margin:
            return 3
        elif ph >= 4 and valid and gw < x[XI["p_thick"]] - p.gf_margin:
            return 4
        return 0

    def predict_episode(self, ep) -> np.ndarray:
        self.reset()
        return np.array([self.step(x) for x in ep["raw"]], np.int64)

    def params(self):
        return asdict(self.p)

    def fit(self, episodes, score, grids=None):
        """Coarse per-rule grid search on `episodes`; score(y_true_steps, y_pred_steps, class_id) -> F1 of that class."""
        grids = grids or dict(sweep=[0.0, 0.006, 0.012, 0.02, 0.03], n_sweeps=[1, 2, 3], n_lost=[5, 10, 20, 30, 50],
                              miss_margin=[0.0, 0.0008, 0.0015, 0.003], gf_margin=[0.0, 0.0008, 0.0015, 0.003, 0.006])
        cls = dict(sweep=1, n_sweeps=1, n_lost=2, miss_margin=3, gf_margin=4)
        y = np.concatenate([e["y"] for e in episodes])
        for k, vals in grids.items():
            best = None
            for v in vals:
                setattr(self.p, k, v)
                pred = np.concatenate([self.predict_episode(e) for e in episodes])
                s = score(y, pred, cls[k])
                if best is None or s > best[0]:
                    best = (s, v)
            setattr(self.p, k, best[1])
        return self.p

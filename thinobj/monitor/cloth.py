"""Cloth skill G: learned failure monitor and learned recovery (docs/kumas_notlar.md).

Monitor: a GRU over the last WINDOW steps of the observable features of thinobj/skills/cloth_pinch.observe (phase, gripper command
and opening, joint torques, eef relative to the target, eef height) plus their causal differences -> class of the current step:
0 normal, 1 miss (the fingers closed on nothing), 2 slip (the cloth was lost during the lift), 3 blocked (the fingers cannot close). It only decides from the close phase on.

Recovery: a success model P(lift | perceived cloth, theta), gradient-boosted trees over the depth perception summary, the local cloth
height at the pinch point and theta. The recovery policy samples candidate thetas and takes the most likely to lift; no hand-written
retry rule. Both are trained on tools/cloth_collect.py episodes (random theta), tools/cloth_train.py."""
from __future__ import annotations

import pickle

import numpy as np
import torch

from .learned import WindowGRU

CLASSES = ["normal", "miss", "slip", "blocked"]
WINDOW = 16
N_PH = 5
DIFF_COLS = [N_PH + 1, N_PH + 12]           # gripper opening, eef height (observe(): 5 phase, cmd, opening, 7 torques, 3 eef-target, eef z, vertical force)


def features(X: np.ndarray) -> np.ndarray:
    """(T, 19) raw observe() rows -> (T, 21): + per-step differences of the opening and the eef height (x1000: mm per step)."""
    d = np.zeros((len(X), len(DIFF_COLS)), np.float32)
    if len(X) > 1:
        d[1:] = np.diff(X[:, DIFF_COLS], axis=0) * 1000
    return np.concatenate([X, d], 1).astype(np.float32)


def windows(F: np.ndarray) -> np.ndarray:
    """(T, D) -> (T, WINDOW, D), the window ending at each step (left-padded with the first row)."""
    pad = np.concatenate([np.repeat(F[:1], WINDOW - 1, 0), F])
    idx = np.arange(len(F))[:, None] + np.arange(WINDOW)[None]
    return pad[idx]


class ClothMonitor:
    """Streaming wrapper. step(x_raw) -> class id (0 before the close phase). p_fail: report a failure class only if
    P(any failure) = 1 - P(normal) is above it (None: the most likely class)."""

    def __init__(self, model, mean, std, p_fail=None):
        self.model, self.mean, self.std, self.p_fail = model.eval(), mean, std, p_fail
        self.reset()

    def reset(self):
        self.rows = []

    @torch.no_grad()
    def step(self, x) -> int:
        self.rows.append(np.asarray(x, np.float32))
        if x[:N_PH].argmax() < 2:
            return 0
        tail = np.stack(self.rows[-(WINDOW + 1):])
        F = features(tail)[-WINDOW:]
        if len(F) < WINDOW:
            F = np.concatenate([np.repeat(F[:1], WINDOW - len(F), 0), F])
        t = torch.from_numpy((F - self.mean) / self.std).float()[None]
        logits = self.model(t)[0]
        if self.p_fail is None:
            return int(logits.argmax())
        p = torch.softmax(logits, 0)
        return int(p[1:].argmax()) + 1 if 1 - float(p[0]) > self.p_fail else 0


def save_monitor(path, model, mean, std, meta):
    torch.save(dict(state=model.state_dict(), mean=mean, std=std, meta=meta), path)


def load_monitor(path, p_fail=None) -> ClothMonitor:
    d = torch.load(path, map_location="cpu", weights_only=False)
    m = WindowGRU(d["meta"]["d_in"], d["meta"]["hidden"], n_cls=len(CLASSES))
    m.load_state_dict(d["state"])
    return ClothMonitor(m, d["mean"], d["std"], p_fail)


# ---------------------------------------------------------------- recovery: success model over theta
def prev_features(prev, xy) -> list:
    """The previous attempt of the episode: its failure class (the monitor's alarm; the label in the training data), the height where it
    felt the ground, and how far the new pinch point is from the old one. All zero on the first attempt."""
    if prev is None or "xy" not in prev:
        return [0.0] * 7
    c = prev.get("alarm_class")
    if c is None:
        c = int(prev["labels"].max()) if len(prev.get("labels", [])) else 0
    d = np.asarray(xy) - np.asarray(prev["xy"])
    return [1.0, c == 1, c == 2, c == 3, float(prev.get("felt", {}).get("z", -0.01)), float(np.hypot(*d)), float(prev["theta"]["press"])]


def theta_features(per: dict, th, local_top: float, prev=None, xy=(0.0, 0.0)) -> np.ndarray:
    """Perceived cloth summary + local height at the pinch point + theta + previous attempt (all observable)."""
    ext = np.asarray(per["extent"], float)
    return np.concatenate([[ext[0], ext[1], per["top"], per["n"] / 1000.0, local_top,
                            np.hypot(th.u, th.v)], th.vec(), prev_features(prev, xy)]).astype(np.float32)


class LearnedRecovery:
    """theta = argmax over n_cand random candidates of P(lift | features). The first attempt may use it too (first=True)."""

    def __init__(self, clf, n_cand: int = 256, first: bool = False, nominal=None):
        self.clf, self.n_cand, self.first, self.nominal = clf, n_cand, first, nominal

    def __call__(self, per, k, history, rng):
        from thinobj.skills import cloth_pinch as G
        if k == 0 and not self.first:
            return self.nominal or G.Theta()
        cands = [G.random_theta(rng) for _ in range(self.n_cand)]
        prev = history[-1] if history else None
        xys = [G.target_of(per, th, 0.0)[0] for th in cands]
        Xc = np.stack([theta_features(per, th, G.local_top(per, xy), prev, xy) for th, xy in zip(cands, xys)])
        p = self.clf.predict_proba(Xc)[:, 1]
        return cands[int(np.argmax(p))]


def load_recovery(path, **kw) -> LearnedRecovery:
    with open(path, "rb") as f:
        return LearnedRecovery(pickle.load(f), **kw)

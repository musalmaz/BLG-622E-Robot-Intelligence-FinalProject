"""Phase 5: failure-dataset loading, per-step features and labels, sliding windows.

Detection classes (rare classes merged; episodes labelled `other` are excluded: their onset is the episode end, not a
detectable event):  0 normal, 1 no_contact, 2 overshoot, 3 miss, 4 grasp_fail (= excess_rotation | slip | drop).
Per-step label: normal before the labelled onset, the failure class from the onset on.
Features use ONLY X (what the controller can observe: phase, action, gripper width, joint torques, eef pose,
perception outputs); G (ground truth/contact forces) is never a model input.
"""
from __future__ import annotations

import glob
import json

import numpy as np

from ..data.signals import GI, XI

CLASSES = ["normal", "no_contact", "overshoot", "miss", "grasp_fail"]
MERGE = {"normal": 0, "no_contact": 1, "overshoot": 2, "miss": 3, "excess_rotation": 4, "slip": 4, "drop": 4}
PH_OH = 6
WINDOW = 16                      # 0.8 s at 20 Hz


STALE_CAP, PTIME_CAP = 60, 200


class Counters:
    """Causal counters shared by the batch and the streaming path: steps the perception has been stale (valid estimate but not
    refreshed: the object left the depth view) and steps spent in the current phase."""

    def __init__(self):
        self.stale, self.ptime, self.ph = 0, 0, -1

    def update(self, x):
        valid, fresh, ph = x[XI["p_valid"]] > 0.5, x[XI["p_fresh"]] > 0.5, int(x[XI["phase"]])
        self.stale = self.stale + 1 if (valid and not fresh) else 0
        self.ptime = self.ptime + 1 if ph == self.ph else 0
        self.ph = ph
        return [min(self.stale, STALE_CAP) / STALE_CAP, min(self.ptime, PTIME_CAP) / PTIME_CAP]


def step_features(X: np.ndarray) -> np.ndarray:
    """(T, 32) raw -> (T, D) causal per-step features (NaN-free)."""
    c = Counters()
    extra = np.array([c.update(x) for x in X], np.float32)
    return np.concatenate([_core_features(X), extra], 1)


def _core_features(X: np.ndarray) -> np.ndarray:
    ph = X[:, XI["phase"]].astype(int).clip(0, PH_OH - 1)
    oh = np.eye(PH_OH, dtype=np.float32)[ph]
    valid = X[:, XI["p_valid"]:XI["p_valid"] + 1]
    perc = np.nan_to_num(X[:, XI["p_fresh"]:])                 # p_fresh .. p_edge_dist
    base = np.concatenate([X[:, XI["act0"]:XI["tau6"] + 1], X[:, XI["eef_x"]:XI["eef_qw"] + 1]], 1)
    kin = np.concatenate([X[:, XI["eef_x"]:XI["eef_z"] + 1], X[:, XI["grip_width"]:XI["grip_width"] + 1]], 1)
    dkin = np.diff(kin, axis=0, prepend=kin[:1])               # causal velocities (first step 0)
    dper = np.diff(perc, axis=0, prepend=perc[:1])
    return np.concatenate([oh, valid, perc, base, dkin * 20, dper * 20], 1).astype(np.float32)


def _step_labels(label: str, onset: int, T: int):
    y = np.zeros(T, np.int64)
    if label in MERGE and label != "normal" and onset >= 0:
        y[onset:] = MERGE[label]
    return y


def no_contact_onset(X, G, f_contact=0.05, behind=0.03):
    """Phase-4 labels put the no_contact onset at the episode end (timeout). Physical onset used here: the pusher was behind
    the object (rel_y > behind), then swept past its centre (rel_y < 0) without any pusher-object contact so far."""
    push = X[:, XI["phase"]] == 0
    rel_y = G[:, GI["rel_y"]]
    f = np.maximum.accumulate(G[:, GI["f_other"]])
    seen_behind = np.maximum.accumulate(push & (rel_y > behind))
    hit = np.flatnonzero(push & seen_behind & (rel_y < 0) & (f < f_contact))
    return int(hit[0]) if len(hit) else -1


def load_split(split: str, root="data/failure"):
    """-> list of episodes: dict(raw (T,32), feat (T,D), y (T,), onset, label, meta)."""
    eps = []
    for path in sorted(glob.glob(f"{root}/{split}_*.npz")):
        z = np.load(path)
        X, G, es, meta = z["X"], z["G"], z["ep_start"], json.loads(str(z["meta"]))
        ends = list(es[1:]) + [len(X)]
        for a, b, m in zip(es, ends, meta):
            if m["label"] == "other":
                continue
            x = X[a:b]
            lab, onset = m["label"], m["onset"]
            if lab == "no_contact":
                onset = no_contact_onset(x, G[a:b])
                if onset < 0:                       # never swept past the object: not a detectable event -> skip
                    continue
            eps.append(dict(raw=x, feat=step_features(x), y=_step_labels(lab, onset, len(x)),
                            onset=onset, label=MERGE[lab], meta=m))
    return eps


def windows(ep, W=WINDOW):
    """All causal windows (T, W, D); steps before the episode start are padded with the first step."""
    f = ep["feat"]
    pad = np.concatenate([np.repeat(f[:1], W - 1, 0), f], 0)
    idx = np.arange(len(f))[:, None] + np.arange(W)[None]
    return pad[idx]

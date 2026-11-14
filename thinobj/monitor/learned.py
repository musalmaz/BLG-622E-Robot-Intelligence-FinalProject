"""Phase 5: learned failure monitor. Small GRU over the last WINDOW steps (0.8 s) -> class logits for the CURRENT step."""
from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn

from .dataset import CLASSES, STALE_CAP, WINDOW, Counters, _core_features


class WindowGRU(nn.Module):
    def __init__(self, d_in, hidden=64, n_cls=len(CLASSES), arch="gru"):
        super().__init__()
        self.arch = arch
        if arch == "gru":
            self.rnn = nn.GRU(d_in, hidden, batch_first=True)
            self.head = nn.Sequential(nn.Linear(hidden, hidden), nn.ReLU(), nn.Linear(hidden, n_cls))
        else:                                   # MLP on the flattened window
            self.rnn = None
            self.head = nn.Sequential(nn.Linear(d_in * WINDOW, 2 * hidden), nn.ReLU(), nn.Linear(2 * hidden, hidden),
                                      nn.ReLU(), nn.Linear(hidden, n_cls))

    def forward(self, x):                        # (B, W, D)
        if self.arch == "gru":
            return self.head(self.rnn(x)[0][:, -1])
        return self.head(x.flatten(1))


class LearnedMonitor:
    """Streaming wrapper: keeps the last WINDOW feature rows; `step(x_raw)` -> class id. Same API as RuleMonitor."""

    def __init__(self, model, mean, std, device="cpu", gate_stale=5):
        """gate_stale: an `overshoot` prediction is only passed on once the perception has been stale for this many steps (the
        object left the depth view). Without it the model sometimes anticipates the onset from the pusher motion alone and
        fires on hard (2 mm) successful pushes. 0 disables the gate."""
        self.model, self.mean, self.std, self.device = model.eval().to(device), mean, std, device
        self.gate_stale = gate_stale
        self.reset()

    def reset(self):
        self.buf = []
        self.prev = None
        self.counters = Counters()

    @torch.no_grad()
    def step(self, x) -> int:
        # features need the previous raw rows for the causal differences -> recompute on a 2-row tail
        row = x[None]
        core = _core_features(np.concatenate([self.prev, row]) if self.prev is not None else row)[-1]
        f = np.concatenate([core, np.array(self.counters.update(x), np.float32)])
        self.prev = row
        self.buf.append(f)
        w = self.buf[-WINDOW:]
        w = [w[0]] * (WINDOW - len(w)) + w
        t = torch.from_numpy((np.stack(w) - self.mean) / self.std).float()[None].to(self.device)
        c = int(self.model(t).argmax(1))
        return 0 if (c == 2 and self.counters.stale < self.gate_stale) else c

    @torch.no_grad()
    def predict_episode(self, ep, bs=4096) -> np.ndarray:
        from .dataset import windows
        W = (windows(ep) - self.mean) / self.std
        out = []
        for i in range(0, len(W), bs):
            out.append(self.model(torch.from_numpy(W[i:i + bs]).float().to(self.device)).argmax(1).cpu().numpy())
        pred = np.concatenate(out)
        stale = np.rint(ep["feat"][:, -2] * STALE_CAP)               # same counter as the streaming path
        pred[(pred == 2) & (stale < self.gate_stale)] = 0
        return pred


def save(path, model, mean, std, meta):
    torch.save(dict(state=model.state_dict(), mean=mean, std=std, meta=meta), path)


def load(path, device="cpu", gate_stale=5):
    d = torch.load(path, map_location=device, weights_only=False)
    m = d["meta"]
    model = WindowGRU(m["d_in"], m["hidden"], arch=m["arch"])
    model.load_state_dict(d["state"])
    return LearnedMonitor(model, d["mean"], d["std"], device, gate_stale), m

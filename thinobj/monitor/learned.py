"""Phase 5: learned failure monitor. Small GRU over the last WINDOW steps (0.8 s) -> class logits for the CURRENT step."""
from __future__ import annotations

import numpy as np
import torch
import torch.nn as nn

from .dataset import CLASSES, WINDOW, step_features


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

    def __init__(self, model, mean, std, device="cpu"):
        self.model, self.mean, self.std, self.device = model.eval().to(device), mean, std, device
        self.reset()

    def reset(self):
        self.buf = []
        self.prev = None

    @torch.no_grad()
    def step(self, x) -> int:
        # features need the previous raw rows for the causal differences -> recompute on a 2-row tail
        self.prev_raw = getattr(self, "prev_raw", None)
        row = x[None]
        f = step_features(np.concatenate([self.prev, row]) if self.prev is not None else row)[-1]
        self.prev = row
        self.buf.append(f)
        w = self.buf[-WINDOW:]
        w = [w[0]] * (WINDOW - len(w)) + w
        t = torch.from_numpy((np.stack(w) - self.mean) / self.std).float()[None].to(self.device)
        return int(self.model(t).argmax(1))

    @torch.no_grad()
    def predict_episode(self, ep, bs=4096) -> np.ndarray:
        from .dataset import windows
        W = (windows(ep) - self.mean) / self.std
        out = []
        for i in range(0, len(W), bs):
            out.append(self.model(torch.from_numpy(W[i:i + bs]).float().to(self.device)).argmax(1).cpu().numpy())
        return np.concatenate(out)


def save(path, model, mean, std, meta):
    torch.save(dict(state=model.state_dict(), mean=mean, std=std, meta=meta), path)


def load(path, device="cpu"):
    d = torch.load(path, map_location=device, weights_only=False)
    m = d["meta"]
    model = WindowGRU(m["d_in"], m["hidden"], arch=m["arch"])
    model.load_state_dict(d["state"])
    return LearnedMonitor(model, d["mean"], d["std"], device), m

#!/usr/bin/env python3
"""Fit the alarms of isaac/vlm_alarm.py on tools/vlm_probe.py output: numeric only, and numeric + VLM (full-image questions).
Only rounds in which another push follows count (the alarm cannot act after the goal is met).
  python tools/train_vlm_alarm.py results/isaac/learn_eval/vlm_probe.jsonl data/learn/vlm_alarm.json"""
import json
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isaac"))
from learn_policy import risk_net, round_feats  # noqa: E402
from vlm_alarm import QUESTIONS  # noqa: E402

nets = []
for st in torch.load("data/learn/round.pt", map_location="cpu", weights_only=False)["states"]:
    n = risk_net()
    n.load_state_dict(st)
    nets.append(n.eval())
cache, X, y, seed = {}, [], [], []
for r in map(json.loads, open(sys.argv[1])):
    d = os.path.dirname(os.path.dirname(r["file"]))
    if d not in cache:
        cache[d] = {q["seed"]: q for q in map(json.loads, open(d + "/rows.jsonl"))}
    q, k = cache[d][r["seed"]], r["k"]
    ov, a = q["over_log"], q["a_rounds"][k]
    if ov[k] >= 10 + 30 * a[5] - 4:
        continue
    with torch.no_grad():
        x = torch.from_numpy(round_feats(k, ov[k], ov[k - 1], np.load(f"{d}/ep/{r['seed']}.npz")["obs0_sgbm_scal"], a))
        p = np.mean([torch.sigmoid(n(x)).item() for n in nets])
    X.append([np.log((1 - p) / p)] + [r["scores"]["full:" + n] for n in QUESTIONS])
    y.append(not r["success"]), seed.append(r["seed"])
X, y, seed = np.array(X), np.array(y, float), np.array(seed)


def fit(Z, t, l2=1.0):
    Z = np.c_[np.ones(len(Z)), Z]
    b = np.zeros(Z.shape[1])
    reg = l2 * np.r_[1e-9, np.ones(len(b) - 1)]
    for _ in range(30):
        p = 1 / (1 + np.exp(-Z @ b))
        b -= np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + np.diag(reg), Z.T @ (p - t) + reg * b)
    return b


out = {}
print(f"{len(y)} rounds before a push, {int(y.sum())} of failed episodes")
fold = seed.astype(np.uint64) * 2654435761 % 2 ** 32 % 5
for name, c in (("numeric", [0]), ("vlm", list(range(X.shape[1])))):
    mu, sd = X[:, c].mean(0), X[:, c].std(0)
    Z = (X[:, c] - mu) / sd
    s = np.zeros(len(y))
    for k in range(5):
        b = fit(Z[fold != k], y[fold != k])
        s[fold == k] = b[0] + Z[fold == k] @ b[1:]
    thr = float(np.quantile(s[y == 0], .95))
    b = fit(Z, y)
    out[name] = dict(b=b.tolist(), mean=mu.tolist(), std=sd.tolist(), thr=thr)
    print(f"{name}: threshold {thr:.2f}, catches {100 * (s[y == 1] > thr).mean():.0f}% of failed rounds, weights {b.round(2)}")
json.dump(out, open(sys.argv[2], "w"))

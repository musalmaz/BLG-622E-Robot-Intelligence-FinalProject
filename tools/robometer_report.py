#!/usr/bin/env python3
"""Report of tools/robometer_probe.py: do Robometer's per-round outputs predict that the episode will fail, and do they add to the numeric
round model (RoundQ)? Same rounds, 5-fold over seeds, bootstrap over seeds.
  python tools/robometer_report.py <robometer_probe.jsonl>"""
import json
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isaac"))
from learn_policy import risk_net, round_feats  # noqa: E402

nets = []
for st in torch.load("data/learn/round.pt", map_location="cpu", weights_only=False)["states"]:
    n = risk_net()
    n.load_state_dict(st)
    nets.append(n.eval())
cache, X, y, seed, last, lat = {}, [], [], [], [], []
E = [json.loads(l) for l in open(sys.argv[1])]
for e in E:
    d = os.path.dirname(os.path.dirname(e["ep"]))
    if d not in cache:
        cache[d] = {q["seed"]: q for q in map(json.loads, open(d + "/rows.jsonl"))}
    q = cache[d][e["seed"]]
    s0 = np.load(f"{d}/ep/{e['seed']}.npz")["obs0_sgbm_scal"]
    lat.append(e["s"] / e["n"])
    if e["n"] != e["n_rounds"]:
        continue
    P, S = np.array(e["progress"]), np.log(np.clip(e["success_p"], 1e-6, 1 - 1e-6) / (1 - np.clip(e["success_p"], 1e-6, 1 - 1e-6)))
    for k in range(1, e["n"]):
        with torch.no_grad():
            x = torch.from_numpy(round_feats(k, q["over_log"][k], q["over_log"][k - 1], s0, q["a_rounds"][k]))
            p = np.mean([torch.sigmoid(n(x)).item() for n in nets])
        X.append([np.log((1 - p) / p), -P[k], -(P[k] - P[k - 1]), -(P[k] - P[0]), -S[k], -(S[k] - S[k - 1])])
        y.append(not e["success"]), seed.append(e["seed"]), last.append(k == e["n"] - 1)
X, y, seed, last = np.array(X), np.array(y), np.array(seed), np.array(last)
N = ["numeric RoundQ", "low progress", "small progress gain", "small total gain", "low success p", "success p drop"]


def auc(y, s):
    a, b = s[y][:, None], s[~y][None]
    return float((a > b).mean() + .5 * (a == b).mean())


def ci(fn, m):
    rng, idx = np.random.default_rng(0), np.flatnonzero(m)
    u, inv = np.unique(seed[idx], return_inverse=True)
    g = [idx[inv == i] for i in range(len(u))]
    v = []
    for _ in range(400):
        j = np.concatenate([g[i] for i in rng.integers(len(u), size=len(u))])
        if y[j].any() and (~y[j]).any():
            v.append(fn(j))
    return f"{fn(idx):.3f} [{np.percentile(v, 2.5):.3f}, {np.percentile(v, 97.5):.3f}]"


def fit(Z, t):
    Z = np.c_[np.ones(len(Z)), Z]
    b, r = np.zeros(Z.shape[1]), np.r_[1e-9, np.ones(Z.shape[1] - 1)]
    for _ in range(30):
        p = 1 / (1 + np.exp(-Z @ b))
        b -= np.linalg.solve((Z * (p * (1 - p))[:, None]).T @ Z + np.diag(r), Z.T @ (p - t) + r * b)
    return b


print(f"{len(E)} episodes ({sum(not e['success'] for e in E)} failed), {len(y)} rounds ({y.sum()} of failed); {np.median(lat):.2f} s per frame")
for t, m in (("all rounds", np.ones(len(y), bool)), ("last round", last)):
    print(f"== {t}: {m.sum()} rounds, {(y & m).sum()} failed")
    for i, n in enumerate(N):
        print(f"  {n:20s} AUC", ci(lambda j: auc(y[j], X[j, i]), m))
Z = (X - X.mean(0)) / X.std(0)
f = seed.astype(np.uint64) * 2654435761 % 2 ** 32 % 5
P = {}
for n, c in (("numeric", [0]), ("Robometer", [1, 2, 3, 4, 5]), ("numeric+Robometer", list(range(6)))):
    P[n] = np.zeros(len(y))
    for k in range(5):
        b = fit(Z[f != k][:, c], y[f != k].astype(float))
        P[n][f == k] = b[0] + Z[f == k][:, c] @ b[1:]
al = np.ones(len(y), bool)
print("== logistic combination, 5-fold over seeds")
for n, s in P.items():
    print(f"  {n:18s} AUC", ci(lambda j: auc(y[j], s[j]), al), f" at 5% false alarms catches {100 * (s[y] > np.quantile(s[~y], .95)).mean():.0f}% of failed rounds")
print("  gain", ci(lambda j: auc(y[j], P["numeric+Robometer"][j]) - auc(y[j], P["numeric"][j]), al))

#!/usr/bin/env python3
"""Round-level success model of skill L: Q_r(round state, a) = P(episode success | state at push round k >= 1, parameters a of that round),
for re-choosing the push parameters after every re-measurement (isaac/learn_policy.py, RoundQ). All failure types count.
Trained on isaac/collect_learn.py rows; the --round-eps data (parameters changed between rounds) is what separates state from action.
  python tools/train_round.py --data <dirs> --out data/learn/round.pt [--folds 5]
Report: 5-fold cross-validation over episodes, on the rounds whose parameters were re-drawn at random: AUC of Q_r(s, a) against the AUC
of the state value V(s) = mean over behaviour actions (no knowledge of a). Only the difference is usable for choosing an action."""
import argparse
import json
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isaac"))
from learn_policy import PRIOR_P, behaviour, risk_net, round_feats  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--data", nargs="+", required=True)
p.add_argument("--out", required=True)
p.add_argument("--folds", type=int, default=5)
p.add_argument("--ensemble", type=int, default=5)
p.add_argument("--epochs", type=int, default=12)
a = p.parse_args()
torch.manual_seed(0)
dev = "cuda" if torch.cuda.is_available() else "cpu"
X, Y, E, RE, ST = [], [], [], [], []
for d in a.data:
    for line in open(os.path.join(d, "rows.jsonl")):
        r = json.loads(line) if line.strip() else {}
        if not r.get("a_push") or not r.get("over_log"):
            continue
        ov = r["over_log"]
        ar = r.get("a_rounds") or [r["a_push"]] * len(ov)
        scal0 = np.load(os.path.join(d, "ep", f"{r['seed']}.npz"))["obs0_sgbm_scal"]
        for k in range(1, min(len(ov), 6)):
            X.append(round_feats(k, ov[k], ov[k - 1], scal0, ar[k])[0])
            Y.append(r["success"]), E.append(r["seed"]), RE.append(ar[k] != ar[k - 1]), ST.append((k, ov[k], ov[k - 1], scal0))
X, Y, E, RE = np.array(X, np.float32), np.array(Y, np.float32), np.array(E), np.array(RE)
print(f"{len(Y)} rounds of {len(np.unique(E))} episodes, success {Y.mean():.3f}; re-drawn rounds {RE.sum()}, success {Y[RE].mean():.3f}")


def auc(y, q):
    y = y > 0.5
    d = q[y][:, None] - q[~y][None]
    return float((d > 0).mean() + 0.5 * (d == 0).mean())


def fit(tr, rng):
    eps = np.unique(E[tr])
    w = np.bincount(np.searchsorted(eps, rng.choice(eps, len(eps))), minlength=len(eps))[np.searchsorted(eps, E[tr])]
    i = np.repeat(tr, w)
    Xm = X[i].copy()
    Xm[:, 9] = 1 - Xm[:, 9]
    Xt, Yt = torch.from_numpy(np.concatenate([X[i], Xm])).to(dev), torch.from_numpy(np.concatenate([Y[i], Y[i]])).to(dev)
    net = risk_net().to(dev)
    opt = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=1e-2)
    for _ in range(a.epochs):
        for j in torch.randperm(len(Yt), device=dev).split(1024):
            loss = F.binary_cross_entropy_with_logits(net(Xt[j])[:, 0], Yt[j])
            opt.zero_grad()
            loss.backward()
            opt.step()
    return net.eval()


@torch.no_grad()
def Q(nets, x):
    return np.stack([torch.sigmoid(n(torch.from_numpy(x).to(dev))[:, 0]).cpu().numpy() for n in nets])


rng = np.random.default_rng(1)
fold = (E.astype(np.uint64) * 2654435761 % 2 ** 32) % a.folds
qa, vs, kept, best = (np.full(len(Y), np.nan) for _ in range(4))
A = behaviour(rng, PRIOR_P, 6, 256)
for f in range(a.folds):
    nets = [fit(np.flatnonzero(fold != f), rng) for _ in range(2)]
    te = np.flatnonzero((fold == f) & RE)
    qa[te] = Q(nets, X[te]).mean(0)
    C = np.concatenate([round_feats(*ST[i], A) for i in te])
    q = Q(nets, C).reshape(2, len(te), -1)
    vs[te], best[te] = q.mean((0, 2)), (q.mean(0) - q.std(0)).max(1)
i = RE & ~np.isnan(qa)
y, adv = Y[i], (qa - vs)[i]
boot = np.random.default_rng(2)
ue, inv = np.unique(E[i], return_inverse=True)
groups = [np.flatnonzero(inv == g) for g in range(len(ue))]
D = []
for _ in range(200):
    j = np.concatenate([groups[g] for g in boot.integers(len(ue), size=len(ue))])
    D.append(auc(y[j], qa[i][j]) - auc(y[j], vs[i][j]))
print(f"re-drawn rounds, CV: AUC Q(s,a) {auc(y, qa[i]):.3f}, V(s) {auc(y, vs[i]):.3f}, difference 95% CI [{np.percentile(D, 2.5):.3f}, {np.percentile(D, 97.5):.3f}]")
for b in np.array_split(np.argsort(adv), 5):
    print(f"  advantage {adv[b].mean():+.3f}: success {y[b].mean():.3f}, V(s) {vs[i][b].mean():.3f}, actual - V(s) {y[b].mean() - vs[i][b].mean():+.3f}")
print(f"best candidate LCB mean {best[i].mean():.3f}")
nets = [fit(np.arange(len(Y)), rng) for _ in range(a.ensemble)]
torch.save(dict(states=[{k: v.cpu() for k, v in n.state_dict().items()} for n in nets], data=a.data), a.out)
print("saved", a.out)

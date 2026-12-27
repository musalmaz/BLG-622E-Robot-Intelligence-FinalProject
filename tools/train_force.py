#!/usr/bin/env python3
"""Table-force risk of one push round, P(robot_table_force stop | round state, a_p), for the per-round push selection of skill L
(isaac/learn_policy.py, ForceAware). Needs no new data: every round is recovered from over_log of the isaac/collect_learn.py rows.
  python tools/train_force.py --data <dirs> [--test <dirs>] --out data/learn/force.pt"""
import argparse
import json
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isaac"))
from learn_policy import N_ROUND, risk_net, round_feats  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--data", nargs="+", required=True)
p.add_argument("--test", nargs="*", default=[])
p.add_argument("--out", required=True)
p.add_argument("--ensemble", type=int, default=5)
p.add_argument("--epochs", type=int, default=30)
a = p.parse_args()
torch.manual_seed(0)
dev = "cuda" if torch.cuda.is_available() else "cpu"


def read(dirs):
    X, Y, E = [], [], []
    for d in dirs:
        for line in open(os.path.join(d, "rows.jsonl")):
            r = json.loads(line) if line.strip() else {}
            if not r.get("a_push") or not r.get("over_log"):
                continue
            scal0 = np.load(os.path.join(d, "ep", f"{r['seed']}.npz"))["obs0_sgbm_scal"]
            stop, ov = r["result"] == "safety:robot_table_force" and r["stage"] == "push", r["over_log"]
            for k, o in enumerate(ov):
                act = (r.get("a_rounds") or [r["a_push"]] * len(ov))[k]
                if o >= 10 + 30 * act[5] - 4 or k == 6:                  # no push in this round
                    break
                X.append(round_feats(k, o, ov[k - 1] if k else None, scal0, act)[0])
                Y.append(stop and k == len(ov) - 1)
                E.append(r["seed"])
    return np.array(X, np.float32), np.array(Y, np.float32), np.array(E)


def auc(y, q):
    y = y > 0.5
    d = q[y][:, None] - q[~y][None]
    return float((d > 0).mean() + 0.5 * (d == 0).mean()) if y.any() else float("nan")


def predict(nets, X):
    with torch.no_grad():
        return np.mean([torch.sigmoid(n(torch.from_numpy(X).to(dev))[:, 0]).cpu().numpy() for n in nets], 0)


X, Y, E = read(a.data)
va = (E.astype(np.uint64) * 2654435761 % 2 ** 32) % 10 == 0                # episode split of tools/train_learn.py
print(f"{len(Y)} push rounds, {Y.sum():.0f} table-force stops; val {va.sum()} rounds, {Y[va].sum():.0f} stops")
rng, nets, eps_tr = np.random.default_rng(1), [], np.unique(E[~va])
by = {e: np.flatnonzero(E == e) for e in eps_tr}
Xv, Yv = torch.from_numpy(X[va]).to(dev), torch.from_numpy(Y[va]).to(dev)
for i in range(a.ensemble):
    tr = np.concatenate([by[e] for e in rng.choice(eps_tr, len(eps_tr))])    # bootstrap over episodes
    Xm = X[tr].copy()
    Xm[:, 9] = 1 - Xm[:, 9]                                                # mirror in x: a_p[1]
    Xt, Yt = torch.from_numpy(np.concatenate([X[tr], Xm])).to(dev), torch.from_numpy(np.concatenate([Y[tr], Y[tr]])).to(dev)
    net = risk_net().to(dev)
    opt, best = torch.optim.AdamW(net.parameters(), 1e-3, weight_decay=1e-2), (1e9, None)
    for ep in range(a.epochs):
        net.train()
        for j in torch.randperm(len(Yt), device=dev).split(512):
            loss = F.binary_cross_entropy_with_logits(net(Xt[j])[:, 0], Yt[j])
            opt.zero_grad()
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            v = float(F.binary_cross_entropy_with_logits(net(Xv)[:, 0], Yv))
        if v < best[0]:
            best = (v, {k: t.detach().clone() for k, t in net.state_dict().items()}, ep)
    net.load_state_dict(best[1])
    nets.append(net.eval())
sets = [("val", X[va], Y[va])] + [(d, *read([d])[:2]) for d in a.test]
for nm, x, y in sets:
    q, pr = predict(nets, x), x[:, 8] >= 0.5
    o = np.array_split(np.argsort(q), 10)
    print(f"{nm}: rounds {len(y)} stops {y.sum():.0f} AUC {auc(y, q):.3f} (press {auc(y[pr], q[pr]):.3f}); mean predicted {q.mean():.4f} "
          f"actual {y.mean():.4f}; top decile predicted {q[o[-1]].mean():.3f} actual {y[o[-1]].mean():.3f}")
torch.save(dict(states=[{k: v.cpu() for k, v in n.state_dict().items()} for n in nets], n_in=N_ROUND, data=a.data), a.out)
print("saved", a.out)

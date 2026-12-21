#!/usr/bin/env python3
"""Train the success predictors of the learned skill L (isaac/learn_policy.py) from isaac/collect_learn.py data.
  python3 tools/train_learn.py --data results/isaac/learn/random_a results/isaac/learn/random_b --out data/learn/l1.pt
Pinch Q_g(o1, a_g): episodes that reached the pinch, label = success. Push Q_p(o0, a_p): every episode, soft label = push_ok x
max_a Q_g(o1, a) (0 when the push left nothing to pinch). Episodes split 90/10 by seed hash for validation (AUC, Brier).
Augmentation: mirror in x (map columns flipped, x offsets of a_p / a_g and the x scalar negated)."""
import argparse
import json
import os
import sys

import numpy as np
import torch
import torch.nn.functional as F

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isaac"))
from learn_policy import LCB_K, PRIOR_G, PRIOR_P, QNet, behaviour, prep, scores, select  # noqa: E402

p = argparse.ArgumentParser()
p.add_argument("--data", nargs="+", required=True)
p.add_argument("--out", required=True)
p.add_argument("--source", default="sgbm", choices=["sgbm", "depth"])
p.add_argument("--epochs", type=int, default=80)
p.add_argument("--seed", type=int, default=0)
p.add_argument("--ensemble", type=int, default=5, help="nets per head, each on a bootstrap resample of the training episodes")
a = p.parse_args()
torch.manual_seed(a.seed)
dev = "cuda" if torch.cuda.is_available() else "cpu"

rows = []
for d in a.data:
    for line in open(os.path.join(d, "rows.jsonl")):
        if line.strip():
            r = json.loads(line)
            # data v0 stopped at push_short even with overhang past the edge; v1 pinches then, so those v0 labels are invalid
            if r.get("data_v", 0) < 1 and r.get("result") == "fail:push_short" and (r.get("over_log") or [0])[-1] >= 3.0:
                continue
            f = os.path.join(d, "ep", f"{r['seed']}.npz")
            if os.path.exists(f):
                rows.append((r, f))
print(f"{len(rows)} episodes, success {sum(r['success'] for r, _ in rows)}, push_ok {sum(bool(r.get('push_ok')) for r, _ in rows)}")


def is_val(seed):
    return (seed * 2654435761 % 2 ** 32) % 10 == 0


def stack(items):
    M, S, A, Y, V = [], [], [], [], []
    for m, s, act, y, v in items:
        M.append(m), S.append(s), A.append(act), Y.append(y), V.append(v)
    return [np.stack(x).astype(np.float32) for x in (M, S, A)] + [np.array(Y, np.float32), np.array(V, bool)]


pin, pus = [], []
for r, f in rows:
    z = np.load(f)
    k0, k1 = f"obs0_{a.source}", f"obs1_{a.source}"
    if k1 + "_maps" in z and "a_pinch" in z:
        m, s = prep(z[k1 + "_maps"], z[k1 + "_scal"])
        pin.append((m, s, z["a_pinch"], float(r["success"]), is_val(r["seed"])))
    if k0 + "_maps" in z and "a_push" in z:
        m, s = prep(z[k0 + "_maps"], z[k0 + "_scal"])
        o1 = (z[k1 + "_maps"], z[k1 + "_scal"]) if k1 + "_maps" in z else None
        pus.append(dict(m=m, s=s, a=z["a_push"], push_ok=bool(r.get("push_ok")), o1=o1, val=is_val(r["seed"]), success=r["success"]))
print(f"pinch set {len(pin)} (success {sum(x[3] for x in pin):.0f}), push set {len(pus)}")


def mirror(m, s, act, x_idx):
    m = m[..., ::-1].copy()
    s = s.copy()
    s[:, 1] *= -1
    act = act.copy()
    act[:, x_idx] = 1 - act[:, x_idx]
    return m, s, act


def auc(y, q):
    y = np.asarray(y) > 0.5
    if y.all() or (~y).all():
        return float("nan")
    order = np.argsort(q)
    rank = np.empty(len(q))
    rank[order] = np.arange(1, len(q) + 1)
    return float((rank[y].sum() - y.sum() * (y.sum() + 1) / 2) / (y.sum() * (~y).sum()))


def train(M, S, A, Y, V, x_idx, name, boot=None):
    net = QNet(A.shape[1]).to(dev)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-3)
    tr, va = ~V, V
    idx = np.flatnonzero(tr) if boot is None else boot.choice(np.flatnonzero(tr), int(tr.sum()), replace=True)
    Mt, St, At, Yt = M[idx], S[idx], A[idx], Y[idx]
    mm, ss, aa = mirror(Mt, St, At, x_idx)
    Mt, St, At, Yt = (np.concatenate(x) for x in ((Mt, mm), (St, ss), (At, aa), (Yt, Yt)))
    T = [torch.from_numpy(x).to(dev) for x in (Mt, St, At, Yt)]
    Vt = [torch.from_numpy(x).to(dev) for x in (M[va], S[va], A[va])]
    n, bs, best = len(Yt), 256, (1e9, None)
    for ep in range(a.epochs):
        net.train()
        perm = torch.randperm(n, device=dev)
        for i in range(0, n, bs):
            j = perm[i:i + bs]
            loss = F.binary_cross_entropy_with_logits(net(T[0][j], T[1][j], T[2][j]), T[3][j])
            opt.zero_grad()
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            qv = torch.sigmoid(net(*Vt)).cpu().numpy() if va.any() else np.zeros(0)
        vl = float(F.binary_cross_entropy(torch.from_numpy(qv), torch.from_numpy(Y[va])).item()) if va.any() else 0.0
        if vl < best[0]:
            best = (vl, {k: v.detach().clone() for k, v in net.state_dict().items()}, ep, qv)
        if ep % 20 == 0 or ep == a.epochs - 1:
            print(f"  {name} epoch {ep:3d} train loss {loss.item():.3f} val BCE {vl:.3f} AUC {auc(Y[va], qv):.3f}")
    net.load_state_dict(best[1])
    qv = best[3]
    print(f"  {name}: best epoch {best[2]}, val BCE {best[0]:.3f}, AUC {auc(Y[va], qv):.3f}, Brier {np.mean((qv - Y[va]) ** 2):.3f}, "
          f"n train {int(tr.sum())} val {int(va.sum())}, label mean {Y.mean():.3f}")
    return net.eval()


def train_ens(M, S, A, Y, V, x_idx, name):
    boot = np.random.default_rng(a.seed + 1)
    nets = [train(M, S, A, Y, V, x_idx, f"{name}[{i}]", boot if a.ensemble > 1 else None) for i in range(a.ensemble)]
    with torch.no_grad():
        Vt = [torch.from_numpy(x[V]).to(dev) for x in (M, S, A)]
        q = np.mean([torch.sigmoid(n(*Vt)).cpu().numpy() for n in nets], 0)
    print(f"  {name} ensemble ({len(nets)}): val AUC {auc(Y[V], q):.3f}, Brier {np.mean((q - Y[V]) ** 2):.3f}")
    return nets


def pd_report(nets, obs, prior, A, Y, names, name):
    """Partial dependence of the ensemble mean on each parameter (others from the behaviour distribution, val observations)
    next to the data's success rate in the same 5 bins: the model must reproduce the data's marginal shape."""
    rng = np.random.default_rng(1)
    for j, nm in enumerate(names):
        pdv, emp = [], []
        for b in range(5):
            v = (b + 0.5) / 5
            pdv.append(np.mean([_pd_one(nets, m, s_, prior, A.shape[1], j, v, rng) for m, s_ in obs]))
            sel = np.minimum((A[:, j] * 5).astype(int), 4) == b
            emp.append(Y[sel].mean() if sel.any() else float("nan"))
        print(f"  {name} PD {nm:6s} model " + " ".join(f"{x:.2f}" for x in pdv) + " | data " + " ".join(f"{x:.2f}" for x in emp))


def _pd_one(nets, m, s_, prior, n_act, j, v, rng):
    C = behaviour(rng, prior, n_act, 32)
    C[:, j] = v
    return scores(nets, m, s_, C)[1].mean()


def chosen_report(nets, obs, prior, n_act, name):
    """Mean and spread of the selected parameters on validation observations, to compare with the data's success by bin."""
    rng = np.random.default_rng(0)
    C = np.array([select(nets, m, s, prior, n_act, rng)[0] for m, s in obs])
    print(f"  {name} chosen on {len(C)} val obs: mean {np.round(C.mean(0), 2).tolist()} std {np.round(C.std(0), 2).tolist()}")


M, S, A, Y, V = stack(pin)
qg = train_ens(M, S, A, Y, V, [0], "pinch")
# raw (unprepped) val observations for the selection report
raw1 = [(np.load(f)[f"obs1_{a.source}_maps"], np.load(f)[f"obs1_{a.source}_scal"]) for r, f in rows
        if is_val(r["seed"]) and f"obs1_{a.source}_maps" in np.load(f)][:60]
chosen_report(qg, raw1, PRIOR_G, A.shape[1], "pinch")
pd_report(qg, raw1, PRIOR_G, A, Y, ["x", "z", "ins", "pitch"], "pinch")
# push labels: push_ok x V(o1), V(o1) = max over behaviour candidates of the pinch ensemble's LCB
rng = np.random.default_rng(a.seed)
items = []
for x in pus:
    v = 0.0
    if x["push_ok"] and x["o1"] is not None:
        v = select(qg, x["o1"][0], x["o1"][1], PRIOR_G, A.shape[1], rng, n=256)[1]
    items.append((x["m"], x["s"], x["a"], v, x["val"]))
M, S, A2, Y, V = stack(items)
print(f"push labels: mean {Y.mean():.3f}, push_ok {np.mean([x['push_ok'] for x in pus]):.3f}")
qp = train_ens(M, S, A2, Y, V, [1], "push")
raw0 = [(np.load(f)[f"obs0_{a.source}_maps"], np.load(f)[f"obs0_{a.source}_scal"]) for r, f in rows if is_val(r["seed"])][:60]
chosen_report(qp, raw0, PRIOR_P, A2.shape[1], "push")
pd_report(qp, raw0, PRIOR_P, A2, np.array([float(x["success"]) for x in pus]), ["mode", "dx", "h_tip", "u", "pitch", "goal"], "push")
os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
torch.save(dict(push=dict(states=[n.cpu().state_dict() for n in qp], n_act=A2.shape[1]),
                pinch=dict(states=[n.cpu().state_dict() for n in qg], n_act=A.shape[1]),
                meta=dict(data=a.data, source=a.source, n=len(rows), epochs=a.epochs, ensemble=a.ensemble, lcb_k=LCB_K)), a.out)
print("saved", a.out)

#!/usr/bin/env python
"""Train the cloth skill G learned monitor (GRU, thinobj/monitor/cloth.py) and the learned recovery (success model over theta) on
tools/cloth_collect.py episodes. Split by episode (seed): 80 % train, 20 % validation. Prints step and attempt-level metrics.
  PYTHONPATH=. python tools/cloth_train.py --data data/cloth/train --out data/cloth"""
import argparse
import glob
import json
import pickle

import numpy as np
import torch
import torch.nn as nn
from sklearn.ensemble import GradientBoostingClassifier
from sklearn.metrics import roc_auc_score

from thinobj.monitor import cloth as M
from thinobj.monitor.learned import WindowGRU
from thinobj.skills import cloth_pinch as G

p = argparse.ArgumentParser()
p.add_argument("--data", nargs="+", default=["data/cloth/train"])
p.add_argument("--out", default="data/cloth")
p.add_argument("--epochs", type=int, default=40)
p.add_argument("--hidden", type=int, default=64)
p.add_argument("--confirm", type=int, nargs="+", default=[3, 5, 8], help="replay the streaming monitor with these confirm counts")
a = p.parse_args()
torch.manual_seed(0)

eps = []
for f in sorted(fp for d in a.data for fp in glob.glob(f"{d}/ep_*.pkl")):
    with open(f, "rb") as fh:
        eps.append(pickle.load(fh))
for e in eps:
    for q, r in zip([None] + e["attempts"][:-1], e["attempts"]):
        r["prev"] = q
rng = np.random.default_rng(0)
seeds = np.array(sorted(e["seed"] for e in eps))
val_seeds = set(rng.choice(seeds, size=max(1, len(seeds) // 5), replace=False).tolist())
att = [(e["seed"] in val_seeds, r) for e in eps for r in e["attempts"] if len(r.get("X", [])) > 0 and r["result"] != "unstable"]
print(f"episodes {len(eps)} (val {len(val_seeds)}), attempts {len(att)}; attempt outcome (max label): "
      f"{dict(zip(M.CLASSES, np.bincount([int(r['labels'].max()) for _, r in att], minlength=len(M.CLASSES)).tolist()))}, "
      f"lifted {sum(r['result'] == 'lifted' for _, r in att)}")


# ------------------------------------------------------------------ monitor
def step_data(rows):
    W, Y = [], []
    for r in rows:
        F = M.features(r["X"])
        ph = r["X"][:, :M.N_PH].argmax(1)
        keep = ph >= 2
        W.append(M.windows(F)[keep])
        Y.append(r["labels"][keep])
    return np.concatenate(W), np.concatenate(Y)


tr = [r for v, r in att if not v]
va = [r for v, r in att if v]
Wtr, Ytr = step_data(tr)
Wva, Yva = step_data(va)
mean = Wtr.reshape(-1, Wtr.shape[-1]).mean(0)
std = Wtr.reshape(-1, Wtr.shape[-1]).std(0) + 1e-6
model = WindowGRU(Wtr.shape[-1], a.hidden, n_cls=len(M.CLASSES))
cnt = np.bincount(Ytr, minlength=len(M.CLASSES)).astype(float)
w = torch.tensor(cnt.sum() / np.maximum(cnt, 1) / len(cnt), dtype=torch.float32)
lossf = nn.CrossEntropyLoss(weight=w)
opt = torch.optim.Adam(model.parameters(), 1e-3)
Xt = torch.from_numpy((Wtr - mean) / std).float()
Yt = torch.from_numpy(Ytr)
Xv = torch.from_numpy((Wva - mean) / std).float()
for ep in range(a.epochs):
    model.train()
    perm = torch.randperm(len(Xt))
    for i in range(0, len(Xt), 256):
        b = perm[i:i + 256]
        opt.zero_grad()
        lossf(model(Xt[b]), Yt[b]).backward()
        opt.step()
    if ep % 10 == 9 or ep == a.epochs - 1:
        model.eval()
        with torch.no_grad():
            pv = model(Xv).argmax(1).numpy()
        print(f"epoch {ep + 1}: val step accuracy {np.mean(pv == Yva):.3f}, per class recall "
              f"{[round(float(np.mean(pv[Yva == c] == c)), 3) if (Yva == c).any() else None for c in range(len(M.CLASSES))]}")
M.save_monitor(f"{a.out}/monitor.pt", model, mean, std, dict(d_in=int(Wtr.shape[-1]), hidden=a.hidden, classes=M.CLASSES))

# attempt-level replay of the streaming monitor (same confirm rule as cloth_pinch.attempt)
mon = M.load_monitor(f"{a.out}/monitor.pt")
for confirm in a.confirm:
    conf = np.zeros((len(M.CLASSES),) * 2, int)   # rows: true attempt class; cols: no alarm, alarm per class
    lat = []
    for r in va:
        mon.reset()
        run_c, run_n, alarm, at = 0, 0, 0, None
        for t, x in enumerate(r["X"]):
            c = mon.step(x)
            if x[:M.N_PH].argmax() < 2:
                continue
            run_c, run_n = (c, run_n + 1) if c == run_c else (c, 1)
            if run_c != 0 and run_n >= confirm:
                alarm, at = run_c, t
                break
        true = int(r["labels"].max())
        conf[true, alarm] += 1
        if alarm and true:
            lat.append(at - int(np.argmax(r["labels"] > 0)))
    print(f"confirm {confirm}: attempt-level (validation), rows true normal/miss/slip/blocked, cols no alarm/miss/slip/blocked: "
          f"{conf.tolist()}; latency median {np.median(lat) if lat else float('nan'):.0f} steps")


# ------------------------------------------------------------------ width-threshold rule (comparison monitor of tools/cloth_eval.py)
def rule_alarm(r, thr, confirm=12):
    X = r["X"]
    n = 0
    for low in (X[:, :M.N_PH].argmax(1) >= 2) & ((X[:, M.N_PH + 1] < thr) | ((X[:, :M.N_PH].argmax(1) >= 3) & (X[:, M.N_PH + 1] > G.BLOCKED_W))):
        n = n + 1 if low else 0
        if n >= confirm:
            return True
    return False


def rule_score(rows, thr):
    al = np.array([rule_alarm(r, thr) for r in rows])
    bad = np.array([r["labels"].max() > 0 for r in rows])
    return float(al[bad].mean()), float(al[~bad].mean())


thrs = np.arange(0.0005, 0.0201, 0.0005)
best = max(thrs, key=lambda t: np.subtract(*rule_score(tr, t)))        # training split: max (detection - false alarm)
print(f"width rule: threshold {best * 1000:.1f} mm, validation detection / false alarm rate {rule_score(va, best)}")
with open(f"{a.out}/rule.json", "w") as f:
    json.dump(dict(thr=float(best)), f)


# ------------------------------------------------------------------ recovery success model
def rec_rows(rows):
    Xr, yr = [], []
    for r in rows:
        if "per" not in r:
            continue
        th = G.Theta(**r["theta"])
        Xr.append(M.theta_features(r["per"], th, r["per"].get("local_top", r["per"]["top"]), r["prev"], r["xy"]))
        yr.append(r["result"] == "lifted")
    return np.stack(Xr), np.array(yr)


Xr, yr = rec_rows(tr)
Xrv, yrv = rec_rows(va)
clf = GradientBoostingClassifier(n_estimators=300, max_depth=3, learning_rate=0.05, subsample=0.8, random_state=0).fit(Xr, yr)
pv = clf.predict_proba(Xrv)[:, 1]
top = pv >= np.quantile(pv, 0.75)
print(f"recovery success model: val AUC {roc_auc_score(yrv, pv):.3f}; lift rate of the top-quarter scored attempts "
      f"{yrv[top].mean():.2f} vs all {yrv.mean():.2f} (val n={len(yrv)})")
names = ["ext_long", "ext_short", "top", "n_pts", "local_top", "r_uv", "u", "v", "press", "cos2yaw", "sin2yaw",
         "retry", "prev_miss", "prev_slip", "prev_blocked", "prev_felt", "dist_prev", "prev_press"]
print("feature importance:", json.dumps({n: round(float(v), 3) for n, v in sorted(zip(names, clf.feature_importances_), key=lambda kv: -kv[1])}))
with open(f"{a.out}/recovery.pkl", "wb") as f:
    pickle.dump(clf, f)

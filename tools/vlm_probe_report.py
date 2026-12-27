#!/usr/bin/env python3
"""Report of tools/vlm_probe.py: does the VLM's answer predict episode failure, and does it add to the numeric round model (RoundQ)?
  python tools/vlm_probe_report.py results/isaac/learn_eval/vlm_probe.jsonl
AUC with 95 % CI (bootstrap over seeds, so repeated rounds / paired conditions are not counted as independent). The best of the 10
question x view scores is chosen on even seeds and reported on odd seeds. Sampled successes are weighted back to their true share."""
import collections
import glob
import json
import os
import sys

import numpy as np
import torch

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "isaac"))
from learn_policy import risk_net, round_feats  # noqa: E402

R = [json.loads(l) for l in open(sys.argv[1])]
nets = []
for st in torch.load("data/learn/round.pt", map_location="cpu", weights_only=False)["states"]:
    n = risk_net()
    n.load_state_dict(st)
    nets.append(n.eval())
rows, total_ok = {}, 0
for d in {os.path.dirname(os.path.dirname(r["file"])) for r in R}:
    for l in open(d + "/rows.jsonl"):
        q = json.loads(l)
        rows[d, q["seed"]] = q
        total_ok += (len(q["over_log"]) - 1) * bool(q["success"]) if q.get("over_log") else 0
num = []
for r in R:
    d = os.path.dirname(os.path.dirname(r["file"]))
    q, k = rows[d, r["seed"]], r["k"]
    x = torch.from_numpy(round_feats(k, q["over_log"][k], q["over_log"][k - 1], np.load(f"{d}/ep/{r['seed']}.npz")["obs0_sgbm_scal"], q["a_rounds"][k]))
    with torch.no_grad():
        p = np.mean([torch.sigmoid(n(x)).item() for n in nets])
    num.append(np.log((1 - p) / p))
num = np.array(num)
y = np.array([not r["success"] for r in R])
seed = np.array([r["seed"] for r in R])
last = np.array([r["k"] == r["n_rounds"] - 1 for r in R])
names = list(R[0]["scores"])
S = np.array([[r["scores"][n] for n in names] for r in R])
w = np.where(y, 1.0, total_ok / max(1, (~y).sum()))


def auc(y, s):
    a, b = s[y][:, None], s[~y][None]
    return float((a > b).mean() + .5 * (a == b).mean())


def ci(fn, m, B=400):
    rng, idx = np.random.default_rng(0), np.flatnonzero(m)
    u, inv = np.unique(seed[idx], return_inverse=True)
    g = [idx[inv == i] for i in range(len(u))]
    v = []
    for _ in range(B):
        j = np.concatenate([g[i] for i in rng.integers(len(u), size=len(u))])
        if y[j].any() and (~y[j]).any():
            v.append(fn(j))
    return f"{fn(idx):.3f} [{np.percentile(v, 2.5):.3f}, {np.percentile(v, 97.5):.3f}]"


def logit_fit(X, t, l2=1.0):
    X = np.c_[np.ones(len(X)), X]
    b = np.zeros(X.shape[1])
    for _ in range(30):
        p = 1 / (1 + np.exp(-X @ b))
        reg = l2 * np.r_[0, np.ones(len(b) - 1)]
        b -= np.linalg.solve((X * (p * (1 - p))[:, None]).T @ X + np.diag(reg + 1e-9), X.T @ (p - t) + reg * b)
    return b


print(f"{len(R)} rounds, {y.sum()} of failed episodes ({len({(os.path.dirname(r['file']), r['seed']) for r in R if not r['success']})} episodes); "
      f"latency first question {np.median([r['lat'][0] for r in R]):.2f} s (p95 {np.percentile([r['lat'][0] for r in R], 95):.2f}), "
      f"further questions {np.median([r['lat'][1:5] for r in R]):.3f} s")
for title, m in (("all rounds", np.ones(len(y), bool)), ("last round before the failure / pinch", last)):
    print(f"== {title}: {m.sum()} rounds, {(y & m).sum()} failed")
    print("  numeric RoundQ  AUC", ci(lambda j: auc(y[j], num[j]), m))
    for i, n in enumerate(names):
        print(f"  VLM {n:12s} AUC", ci(lambda j: auc(y[j], S[j, i]), m), f" says Yes: failed {100 * (S[m & y, i] > 0).mean():.0f}% ok {100 * (S[m & ~y, i] > 0).mean():.0f}%")
even = seed % 2 == 0
bi = int(np.argmax([abs(auc(y[even], S[even, i]) - .5) for i in range(len(names))]))
sg = 1 if auc(y[even], S[even, bi]) > .5 else -1
print(f"== best score on even seeds: {names[bi]} (sign {sg:+d}); odd seeds AUC", ci(lambda j: auc(y[j], sg * S[j, bi]), ~even))
Z = (np.c_[num, S] - np.c_[num, S].mean(0)) / np.c_[num, S].std(0)
f = seed.astype(np.uint64) * 2654435761 % 2 ** 32 % 5
P = {}
for nm, cols in (("numeric", [0]), ("VLM", range(1, Z.shape[1])), ("numeric+VLM", range(Z.shape[1]))):
    P[nm] = np.zeros(len(y))
    for k in range(5):
        b = logit_fit(Z[f != k][:, list(cols)], y[f != k].astype(float))
        P[nm][f == k] = np.c_[np.ones((f == k).sum()), Z[f == k][:, list(cols)]] @ b
al = np.ones(len(y), bool)
print("== logistic combination, 5-fold over seeds")
for nm, s in P.items():
    o = np.argsort(-s)
    fp = np.cumsum(w[o] * ~y[o]) / (w * ~y).sum()
    c = o[:np.searchsorted(fp, .05)]
    prec = y[c].sum() / w[c].sum()
    print(f"  {nm:12s} AUC", ci(lambda j: auc(y[j], s[j]), al), f" at 5% false alarms: catches {100 * y[c].sum() / y.sum():.0f}% of failed rounds, precision {100 * prec:.0f}%")
print("  gain numeric+VLM - numeric", ci(lambda j: auc(y[j], P["numeric+VLM"][j]) - auc(y[j], P["numeric"][j]), al))
print("per result, last round, crop:fallen / crop:fail median logit")
for res, _ in collections.Counter(r["result"] for r in R).most_common():
    m = last & np.array([r["result"] == res for r in R])
    print(f"  {res:28s} n {m.sum():4d}  {np.median(S[m, names.index('crop:fallen')]) if m.any() else np.nan:+.2f}  {np.median(S[m, names.index('crop:fail')]) if m.any() else np.nan:+.2f}  numeric {np.median(num[m]) if m.any() else np.nan:+.2f}")

#!/usr/bin/env python
"""Phase 5: train the learned failure monitor on data/failure (train split), select by val macro-F1 over failure classes.
  python train_monitor.py --arch gru --out data/monitor/gru.pt
Weighted cross-entropy (inverse sqrt class frequency) for the class imbalance."""
import argparse
import json
import os
import time

import numpy as np
import torch
import torch.nn.functional as F

from thinobj.monitor import metrics
from thinobj.monitor.dataset import CLASSES, WINDOW, load_split, windows
from thinobj.monitor.learned import LearnedMonitor, WindowGRU, save

p = argparse.ArgumentParser()
p.add_argument("--arch", default="gru", choices=["gru", "mlp"])
p.add_argument("--hidden", type=int, default=64)
p.add_argument("--epochs", type=int, default=12)
p.add_argument("--bs", type=int, default=512)
p.add_argument("--lr", type=float, default=2e-3)
p.add_argument("--normal-weight", type=float, default=3.0, help="extra multiplier on the normal-class loss weight (fewer false alarms)")
p.add_argument("--fa-penalty", type=float, default=0.5, help="model selection: val macroF1 - fa_penalty * val false-alarm rate")
p.add_argument("--seed", type=int, default=0)
p.add_argument("--out", default="data/monitor/gru.pt")
p.add_argument("--data", default="data/failure", help="failure dataset root (train/val splits)")
a = p.parse_args()
torch.manual_seed(a.seed); np.random.seed(a.seed)
dev = "cuda" if torch.cuda.is_available() else "cpu"

tr, va = load_split("train", a.data), load_split("val", a.data)
Wtr = np.concatenate([windows(e) for e in tr]); ytr = np.concatenate([e["y"] for e in tr])
flat = Wtr[:, -1]
mean, std = flat.mean(0), flat.std(0) + 1e-6
Wtr = ((Wtr - mean) / std).astype(np.float32)
cnt = np.bincount(ytr, minlength=len(CLASSES)).astype(float)
w = (cnt.sum() / np.maximum(cnt, 1)) ** 0.5; w = w / w[cnt > 0].mean(); w[cnt == 0] = 0; w[0] *= a.normal_weight
print("train steps", len(ytr), "class counts", cnt.astype(int).tolist(), "weights", w.round(2).tolist(), flush=True)
Xg, yg, wg = torch.from_numpy(Wtr).to(dev), torch.from_numpy(ytr).to(dev), torch.tensor(w, dtype=torch.float32, device=dev)

model = WindowGRU(Wtr.shape[-1], a.hidden, arch=a.arch).to(dev)
opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-4)
sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, a.epochs)
best = (-1, None)
os.makedirs(os.path.dirname(a.out), exist_ok=True)
for ep in range(a.epochs):
    model.train(); perm = torch.randperm(len(yg), device=dev); tot = 0.0; t0 = time.time()
    for i in range(0, len(perm), a.bs):
        idx = perm[i:i + a.bs]
        loss = F.cross_entropy(model(Xg[idx]), yg[idx], weight=wg)
        opt.zero_grad(); loss.backward(); opt.step(); tot += float(loss) * len(idx)
    sched.step()
    mon = LearnedMonitor(model, mean, std, dev)
    r = metrics.evaluate(va, [mon.predict_episode(e) for e in va])
    sc = r["step_macro_f1_fail"] - a.fa_penalty * r["false_alarm_rate"]
    print(f"epoch {ep + 1}/{a.epochs} loss {tot / len(perm):.4f} val score {sc:.3f} detect {r['detect_rate']:.2f} "
          f"false-alarm {r['false_alarm_rate']:.2f} ({time.time() - t0:.0f}s)", flush=True)
    if sc > best[0]:
        best = (sc, ep + 1)
        save(a.out, model.cpu(), mean, std, dict(d_in=Wtr.shape[-1], hidden=a.hidden, arch=a.arch, epoch=ep + 1, val_score=sc, normal_weight=a.normal_weight))
        model.to(dev)
print("best epoch", best[1], "val macro-F1", round(best[0], 3), "->", a.out)

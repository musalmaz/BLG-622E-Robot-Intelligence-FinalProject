#!/usr/bin/env python
"""Faz 3: RGB bolutleme agini egit (collect_seg_data.py verisiyle) ve val/test IoU'sunu raporla.

  python train_seg.py --epochs 30
Kayip: BCE + Dice (nesne goruntunun <%2'si). Veri artirma: parlaklik/kontrast, gauss gurultusu, yatay cevirme YOK (kamera sabit,
masa kenari hep ayni tarafta).
"""
import argparse
import glob
import json
import os

import numpy as np
import torch
import torch.nn.functional as F

from thinobj.perception.segnet import UNet

p = argparse.ArgumentParser()
p.add_argument("--data", default="data/seg")
p.add_argument("--epochs", type=int, default=30)
p.add_argument("--bs", type=int, default=8)
p.add_argument("--lr", type=float, default=2e-3)
p.add_argument("--out", default="data/seg/segnet.pt")
p.add_argument("--seed", type=int, default=0)
a = p.parse_args()
torch.manual_seed(a.seed)
np.random.seed(a.seed)
dev = "cuda"


def load(split):
    R, M, tag = [], [], []
    for f in sorted(glob.glob(f"{a.data}/{split}_*.npz")):
        d = np.load(f)
        R.append(d["rgb"]); M.append(d["mask"])
        tag += [os.path.basename(f)[len(split) + 1:-4]] * len(d["rgb"])
    return np.concatenate(R), np.concatenate(M), np.array(tag)


Xtr, Ytr, _ = load("train")
Xva, Yva, Tva = load("val")
print(f"train {len(Xtr)} frames, val {len(Xva)} frames, object pixel ratio {Ytr.mean():.4f}", flush=True)
net = UNet().to(dev)
opt = torch.optim.AdamW(net.parameters(), lr=a.lr, weight_decay=1e-4)
steps = a.epochs * (len(Xtr) // a.bs)
sched = torch.optim.lr_scheduler.OneCycleLR(opt, a.lr, total_steps=steps)
scaler = torch.amp.GradScaler()


def aug(x):
    """x: (B,3,H,W) float [0,1]."""
    B = x.shape[0]
    g = torch.empty(B, 1, 1, 1, device=x.device).uniform_(0.6, 1.4)          # parlaklik
    c = torch.empty(B, 1, 1, 1, device=x.device).uniform_(0.8, 1.2)          # kontrast
    m = x.mean((1, 2, 3), keepdim=True)
    x = ((x - m) * c + m) * g
    x = x + torch.randn_like(x) * torch.empty(B, 1, 1, 1, device=x.device).uniform_(0, 0.04)
    return x.clamp(0, 1)


def loss_fn(logit, y):
    bce = F.binary_cross_entropy_with_logits(logit, y, pos_weight=torch.tensor(5.0, device=y.device))
    p_ = torch.sigmoid(logit)
    dice = 1 - (2 * (p_ * y).sum((1, 2)) + 1) / (p_.sum((1, 2)) + y.sum((1, 2)) + 1)
    return bce + dice.mean()


@torch.no_grad()
def evaluate(X, Y):
    net.eval()
    ious = []
    for i in range(0, len(X), 16):
        x = torch.from_numpy(X[i:i + 16]).to(dev).permute(0, 3, 1, 2).float() / 255
        pr = torch.sigmoid(net(x)) > 0.5
        y = torch.from_numpy(Y[i:i + 16]).to(dev).bool()
        inter = (pr & y).sum((1, 2)).float()
        union = (pr | y).sum((1, 2)).float()
        ious += (inter / union.clamp(min=1)).cpu().tolist()
    net.train()
    return np.array(ious)


best = -1
for ep in range(a.epochs):
    perm = np.random.permutation(len(Xtr))
    tot = 0
    for i in range(0, len(perm) - a.bs + 1, a.bs):
        idx = np.sort(perm[i:i + a.bs])
        x = torch.from_numpy(Xtr[idx]).to(dev).permute(0, 3, 1, 2).float() / 255
        y = torch.from_numpy(Ytr[idx]).to(dev).float()
        with torch.autocast("cuda", dtype=torch.float16):
            lo = loss_fn(net(aug(x)).float(), y)
        opt.zero_grad(set_to_none=True)
        scaler.scale(lo).backward()
        scaler.step(opt)
        scaler.update()
        sched.step()
        tot += lo.item()
    iou = evaluate(Xva, Yva)
    print(f"epoch {ep + 1}/{a.epochs} loss {tot / (len(perm) // a.bs):.4f}  val IoU mean {iou.mean():.3f} median {np.median(iou):.3f}", flush=True)
    if iou.mean() > best:
        best = iou.mean()
        torch.save(net.state_dict(), a.out)
print(f"best val IoU {best:.3f} -> {a.out}")

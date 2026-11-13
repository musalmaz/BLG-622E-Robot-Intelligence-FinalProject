#!/usr/bin/env python
"""RGB bolutleme agi: test setinde IoU (nesne tipine ve maske boyutuna gore). python eval_seg.py"""
import argparse
import glob
import os
import numpy as np
import torch
from thinobj.perception.segnet import UNet

ap = argparse.ArgumentParser()
ap.add_argument("--data", default="data/seg")
ap.add_argument("--prefix", default="test", help="test | utest_inst | utest_cls")
ap.add_argument("--weights", default=None, help="default: <data>/segnet.pt")
a = ap.parse_args()
net = UNet().cuda().eval()
net.load_state_dict(torch.load(a.weights or f"{a.data}/segnet.pt"))
allI, allS = [], []
print(f"{a.prefix} set:")
for f in sorted(glob.glob(f"{a.data}/{a.prefix}_*.npz")):
    d = np.load(f)
    I = []
    with torch.no_grad():
        for i in range(0, len(d["rgb"]), 16):
            x = torch.from_numpy(d["rgb"][i:i + 16]).cuda().permute(0, 3, 1, 2).float() / 255
            pr = torch.sigmoid(net(x)) > 0.5
            y = torch.from_numpy(d["mask"][i:i + 16]).cuda().bool()
            I += ((pr & y).sum((1, 2)).float() / (pr | y).sum((1, 2)).clamp(min=1).float()).cpu().tolist()
    I = np.array(I); S = d["mask"].sum((1, 2))
    allI.append(I); allS.append(S)
    print(f"  {os.path.basename(f)[len(a.prefix) + 1:-4]:10s} frames {len(I):4d}  IoU mean {I.mean():.3f} median {np.median(I):.3f}  frames <0.5: {(I < 0.5).sum()}")
I, S = np.concatenate(allI), np.concatenate(allS)
print(f"  ALL        frames {len(I)}  IoU mean {I.mean():.3f}  median {np.median(I):.3f}")
for lo, hi in ((0, 300), (300, 800), (800, 3000)):
    m = (S >= lo) & (S < hi)
    print(f"  mask size [{lo},{hi}) px: frames {m.sum():4d}  IoU mean {I[m].mean():.3f}")

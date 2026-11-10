#!/usr/bin/env python
"""RGB bolutleme agi: test setinde IoU (nesne tipine ve maske boyutuna gore). python eval_seg.py"""
import glob, os
import numpy as np
import torch
from thinobj.perception.segnet import UNet

net = UNet().cuda().eval()
net.load_state_dict(torch.load("data/seg/segnet.pt"))
allI, allS = [], []
print("test seti (egitimde hic gorulmemis tohumlar):")
for f in sorted(glob.glob("data/seg/test_*.npz")):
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
    print(f"  {os.path.basename(f)[5:-4]:10s} kare {len(I):4d}  IoU ort {I.mean():.3f} medyan {np.median(I):.3f}  <0.5 olan kare {(I < 0.5).sum()}")
I, S = np.concatenate(allI), np.concatenate(allS)
print(f"  TUMU       kare {len(I)}  IoU ort {I.mean():.3f}  medyan {np.median(I):.3f}")
for lo, hi in ((0, 300), (300, 800), (800, 3000)):
    m = (S >= lo) & (S < hi)
    print(f"  maske boyutu [{lo},{hi}) px: kare {m.sum():4d}  IoU ort {I[m].mean():.3f}")

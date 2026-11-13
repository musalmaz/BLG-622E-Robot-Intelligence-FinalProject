"""Kucuk U-Net: sol kamera RGB'sinden nesne maskesi (simulasyon maskesi yerine gercek RGB bolutleme).

Girdi ROI kirpimi (352x256) -> tam cozunurluklu olasilik haritasi. Nesne kucuk (~100-1400 px) oldugu icin
ilk katman tam cozunurlukte kalir; 3 kez yarilanir. Egitim: train_seg.py. Kullanim: SegModel.predict(rgb_full)."""
from __future__ import annotations

import os

import numpy as np
import torch
import torch.nn as nn
import torch.nn.functional as F

ROI = (96, 448, 48, 304)             # x0, x1, y0, y1 (collect_seg_data.py ile ayni)


def _blk(i, o):
    return nn.Sequential(nn.Conv2d(i, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True),
                         nn.Conv2d(o, o, 3, padding=1, bias=False), nn.BatchNorm2d(o), nn.ReLU(inplace=True))


class UNet(nn.Module):
    def __init__(self, c=(16, 32, 64, 96)):
        super().__init__()
        self.e = nn.ModuleList([_blk(3, c[0]), _blk(c[0], c[1]), _blk(c[1], c[2]), _blk(c[2], c[3])])
        self.d = nn.ModuleList([_blk(c[3] + c[2], c[2]), _blk(c[2] + c[1], c[1]), _blk(c[1] + c[0], c[0])])
        self.out = nn.Conv2d(c[0], 1, 1)

    def forward(self, x):
        skips = []
        for i, b in enumerate(self.e):
            x = b(x if i == 0 else F.max_pool2d(x, 2))
            skips.append(x)
        x = skips[-1]
        for b, s in zip(self.d, reversed(skips[:-1])):
            x = b(torch.cat([F.interpolate(x, size=s.shape[-2:], mode="bilinear", align_corners=False), s], 1))
        return self.out(x)[:, 0]


class SegModel:
    """Egitilmis agirliklari yukler; tam goruntu (H,W,3 uint8) -> bool maske (H,W). ROI disi = False."""

    def __init__(self, path="data/seg_flatlab/segnet.pt", device=None, thresh=0.5):
        self.dev = device or ("cuda" if torch.cuda.is_available() else "cpu")
        self.net = UNet().to(self.dev).eval()
        self.net.load_state_dict(torch.load(path, map_location=self.dev))
        self.thresh = thresh

    @torch.no_grad()
    def predict(self, rgb):
        x0, x1, y0, y1 = ROI
        x = torch.from_numpy(rgb[y0:y1, x0:x1]).to(self.dev).permute(2, 0, 1)[None].float() / 255.0
        p = torch.sigmoid(self.net(x))[0].cpu().numpy()
        m = np.zeros(rgb.shape[:2], bool)
        m[y0:y1, x0:x1] = p > self.thresh
        return m


_cache: dict = {}


def get_model(path="data/seg_flatlab/segnet.pt"):
    if path not in _cache:
        if not os.path.exists(path):
            raise FileNotFoundError(f"{path} not found: run python train_seg.py first")
        _cache[path] = SegModel(path)
    return _cache[path]

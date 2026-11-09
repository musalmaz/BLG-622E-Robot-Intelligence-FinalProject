"""Fast-FoundationStereo sunucusu. `ffs` conda ortaminda (Python 3.12, torch 2.6) ayri surec olarak calisir;
robosuite ortami (Python 3.10) stdin/stdout uzerinden goruntu yollar, disparite alir.

Protokol (little-endian): istek = uint32 H, uint32 W, H*W*3 uint8 sol, H*W*3 uint8 sag.
                          yanit = uint32 durum (0 = tamam), H*W float32 disparite (px).
H ve W 32'ye bolunmeli degilse InputPadder ile doldurulur. Cikti stdout'a yalniz protokol baytlari yazilir; loglar stderr'e gider.
Kullanim: ffs/bin/python ffs_server.py --repo third_party/Fast-FoundationStereo --model weights/23-36-37/model_best_bp2_serialize.pth
"""
import argparse
import os
import struct
import sys

# stdout protokole ayrilir; kutuphane print'leri stderr'e gitsin
_out = os.fdopen(os.dup(1), "wb", buffering=0)
os.dup2(2, 1)
_in = os.fdopen(os.dup(0), "rb", buffering=0)

p = argparse.ArgumentParser()
p.add_argument("--repo", required=True)
p.add_argument("--model", required=True)
p.add_argument("--valid-iters", type=int, default=8)
p.add_argument("--max-disp", type=int, default=192)
a = p.parse_args()
sys.path.insert(0, a.repo)

import numpy as np
import torch
from core.utils.utils import InputPadder

torch.autograd.set_grad_enabled(False)
model = torch.load(os.path.join(a.repo, a.model) if not os.path.isabs(a.model) else a.model,
                   map_location="cpu", weights_only=False)
model.args.valid_iters = a.valid_iters
model.args.max_disp = a.max_disp
model.cuda().eval()


def read_exact(n):
    buf = bytearray()
    while len(buf) < n:
        chunk = _in.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return bytes(buf)


sys.stderr.write("ffs_server: hazir\n")
sys.stderr.flush()
_out.write(struct.pack("<I", 0))          # el sıkışma: model yuklendi
while True:
    hdr = read_exact(8)
    if hdr is None:
        break
    H, W = struct.unpack("<II", hdr)
    n = H * W * 3
    L = np.frombuffer(read_exact(n), np.uint8).reshape(H, W, 3)
    R = np.frombuffer(read_exact(n), np.uint8).reshape(H, W, 3)
    try:
        l = torch.as_tensor(L.copy()).cuda().float()[None].permute(0, 3, 1, 2)
        r = torch.as_tensor(R.copy()).cuda().float()[None].permute(0, 3, 1, 2)
        padder = InputPadder(l.shape, divis_by=32, force_square=False)
        l, r = padder.pad(l, r)
        with torch.amp.autocast("cuda", enabled=True, dtype=torch.float16):
            disp = model.forward(l, r, iters=a.valid_iters, test_mode=True, optimize_build_volume="pytorch1")
        disp = padder.unpad(disp.float()).data.cpu().numpy().reshape(H, W).clip(0, None).astype(np.float32)
        _out.write(struct.pack("<I", 0) + disp.tobytes())
    except Exception as e:                  # hatada sunucu ayakta kalsin
        sys.stderr.write(f"ffs_server hata: {e!r}\n")
        _out.write(struct.pack("<I", 1) + np.zeros((H, W), np.float32).tobytes())

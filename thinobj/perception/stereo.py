"""Stereo derinlik: stereo_left / stereo_right RGB cifti -> disparite -> derinlik (sol kamera ekseni boyunca).

Kameralar tam paralel ve rektifiye (ayni donusum, baseline kamera x ekseni boyunca; `ThinLift` boyle kurar).
Yontemler: `sgbm` (OpenCV, klasik taban cizgisi). Ogrenme tabanli yontem icin ayni arayuz (`StereoMatcher`).
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass
class StereoCfg:
    method: str = "sgbm"
    block: int = 5
    min_depth: float = 0.40          # m; arama araligini belirler (num_disp = f B / min_depth)
    uniqueness: int = 5
    speckle_window: int = 50
    speckle_range: int = 2
    mode: str = "3way"               # 3way (hizli) | hh (dogruluk)
    ffs_python: str = "~/miniconda3/envs/ffs/bin/python"
    ffs_repo: str = "third_party/Fast-FoundationStereo"
    ffs_model: str = "weights/23-36-37/model_best_bp2_serialize.pth"
    ffs_iters: int = 8


def render_pair(env, renderer_fn, left="stereo_left", right="stereo_right"):
    """Iki kameradan RGB (H,W,3 uint8). `renderer_fn(name)` -> RGB."""
    return renderer_fn(left), renderer_fn(right)


def sgbm_depth(left_rgb, right_rgb, f: float, B: float, c: StereoCfg):
    """Doner: derinlik (m, sol kamera z ekseni), gecerlilik maskesi, disparite (px)."""
    gl = cv2.cvtColor(left_rgb, cv2.COLOR_RGB2GRAY)
    gr = cv2.cvtColor(right_rgb, cv2.COLOR_RGB2GRAY)
    nd = int(np.ceil((f * B / c.min_depth + 8) / 16.0) * 16)
    mode = cv2.STEREO_SGBM_MODE_HH if c.mode == "hh" else cv2.STEREO_SGBM_MODE_SGBM_3WAY
    sg = cv2.StereoSGBM_create(minDisparity=0, numDisparities=nd, blockSize=c.block,
                               P1=8 * c.block ** 2, P2=32 * c.block ** 2, uniquenessRatio=c.uniqueness,
                               speckleWindowSize=c.speckle_window, speckleRange=c.speckle_range, mode=mode)
    disp = sg.compute(gl, gr).astype(np.float32) / 16.0
    ok = disp > 0.5
    depth = np.where(ok, f * B / np.maximum(disp, 1e-3), 0.0)
    return depth.astype(np.float64), ok, disp


class FFSMatcher:
    """Fast-FoundationStereo: ayri `ffs` ortaminda calisan sunucu surecine boru uzerinden baglanir."""

    def __init__(self, python: str, repo: str, model: str, valid_iters: int = 8, max_disp: int = 192):
        import os
        import subprocess
        import struct
        self._struct = struct
        here = os.path.dirname(os.path.abspath(__file__))
        self.proc = subprocess.Popen(
            [os.path.expanduser(python), os.path.join(here, "ffs_server.py"), "--repo", os.path.abspath(repo),
             "--model", model, "--valid-iters", str(valid_iters), "--max-disp", str(max_disp)],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=None, bufsize=0)
        if self._read(4) is None or self._struct.unpack("<I", self._buf)[0] != 0:
            raise RuntimeError("ffs_server failed to start")
        import atexit
        atexit.register(self.close)

    def _read(self, n):
        buf = bytearray()
        while len(buf) < n:
            chunk = self.proc.stdout.read(n - len(buf))
            if not chunk:
                return None
            buf += chunk
        self._buf = bytes(buf)
        return self._buf

    def disparity(self, left_rgb, right_rgb):
        H, W = left_rgb.shape[:2]
        self.proc.stdin.write(self._struct.pack("<II", H, W) + np.ascontiguousarray(left_rgb).tobytes()
                              + np.ascontiguousarray(right_rgb).tobytes())
        if self._read(4) is None:
            raise RuntimeError("ffs_server exited")
        status = self._struct.unpack("<I", self._buf)[0]
        disp = np.frombuffer(self._read(H * W * 4), np.float32).reshape(H, W).copy()
        if status != 0:
            raise RuntimeError("ffs_server inference error")
        return disp

    def close(self):
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except Exception:
            self.proc.kill()


_FFS = {}


def get_ffs(c: "StereoCfg") -> FFSMatcher:
    key = (c.ffs_python, c.ffs_model, c.ffs_iters)
    if key not in _FFS:
        _FFS[key] = FFSMatcher(c.ffs_python, c.ffs_repo, c.ffs_model, c.ffs_iters)
    return _FFS[key]


def ffs_depth(left_rgb, right_rgb, f: float, B: float, c: "StereoCfg"):
    """Doner: derinlik (m), gecerlilik, disparite (px)."""
    disp = get_ffs(c).disparity(left_rgb, right_rgb)
    ok = disp > 0.5
    depth = np.where(ok, f * B / np.maximum(disp, 1e-3), 0.0)
    return depth.astype(np.float64), ok, disp

"""Faz 4: hata etiketlerini MuJoCo temas bilgisi ve GERCEK nesne pozundan otomatik uret (insan etiketi yok).

Hata turleri (yol haritasi): normal, temas yok, asiri donme, asiri tasma, iskalama, kayma, dusme (+ diger).
Kurallar basarisiz bolumlerde sirayla uygulanir (ilk eslesen kazanir; fiziksel olarak erken olan hata once gelir):
  1 overshoot       : kavramadan once (faz<=3) agirlik merkezi masa kenarini asti ya da nesne masadan dustu
  2 excess_rotation : kavramadan once (faz<=2) kutunun yaw'i baslangictan > rot_thresh dondu (disk simetrik: uygulanmaz)
  3 no_contact      : itme fazinda ittirici-nesne temas kuvveti hic esigi gecmedi ve nesne < move_thresh kadar hareket etti
  4 miss            : kapatma fazi bittiginde iki parmak yastigi birden nesneye temas etmiyor
  5 slip / 6 drop  : tutus kuruldu (kaldirma basinda iki yastik temas) ama sonra temas kayboldu;
                      kaybolmadan once nesne-uc islevci goreli konumu > slip_thresh kaydiysa slip (yavas), degilse drop (ani)
  7 other           : yukaridakilerden hicbiri (zaman asimi, algi/guvenlik durdurmasi, ulasilamazlik, ...)
Onset: hatanin fiziksel olarak ilk goruldugu adim (Faz 5 icin "ne zaman" etiketi).
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .signals import GI, XI

TYPES = ["normal", "no_contact", "excess_rotation", "overshoot", "miss", "slip", "drop", "other"]
PH = {"push": 0, "align": 1, "insert": 2, "close": 3, "lift": 4, "hold": 5}


@dataclass
class LabelCfg:
    rot_thresh: float = 0.35           # rad (~20 derece)
    f_contact: float = 0.05            # N: temas var sayilma esigi
    f_pad: float = 0.1                 # N: yastik temasi esigi
    move_thresh: float = 0.004         # m: nesne hareket etmedi
    slip_thresh: float = 0.003         # m: kayma oncesi goreli kayma
    fell_height: float = -0.03         # m: nesne yuksekligi bunun altindaysa masadan dusmus
    lost_steps: int = 3                # temas kaybi icin ardisik adim


def _first(mask):
    i = np.flatnonzero(mask)
    return int(i[0]) if len(i) else -1


def label_episode(X, G, success: bool, shape: str, cfg: LabelCfg = LabelCfg()):
    """X (T,Dx), G (T,Dg) -> dict(label, onset, feats). success ise normal."""
    T = len(X)
    ph = X[:, XI["phase"]]
    yaw = G[:, GI["obj_yaw"]]
    d = yaw - yaw[0]
    dyaw = np.abs((d + np.pi / 2) % np.pi - np.pi / 2) if shape == "box" else np.zeros(T)
    pre = ph <= PH["insert"]
    f1, f2 = G[:, GI["f_pad1"]], G[:, GI["f_pad2"]]
    fo = G[:, GI["f_other"]]
    both = np.minimum(f1, f2) > cfg.f_pad
    feats = dict(max_dyaw_pre=float(dyaw[pre].max()) if pre.any() else 0.0)
    if success:
        return dict(label="normal", onset=-1, feats=feats)

    # 1 asiri tasma
    over = ((G[:, GI["com_past_edge"]] > 0) | (G[:, GI["obj_height"]] < cfg.fell_height)) & (ph <= PH["close"])
    t = _first(over)
    if t >= 0:
        return dict(label="overshoot", onset=t, feats=feats)
    # 2 asiri donme
    t = _first((dyaw > cfg.rot_thresh) & pre)
    if t >= 0:
        return dict(label="excess_rotation", onset=t, feats=feats)
    # 3 temas yok
    push = ph == PH["push"]
    if push.any():
        disp = np.linalg.norm(G[push][:, [GI["obj_x"], GI["obj_y"]]] - G[0, [GI["obj_x"], GI["obj_y"]]], axis=1).max()
        feats["push_max_f"] = float(fo[push].max())
        feats["push_disp"] = float(disp)
        if fo[push].max() < cfg.f_contact and disp < cfg.move_thresh:
            return dict(label="no_contact", onset=int(np.flatnonzero(push)[-1]), feats=feats)
    # 4 iskalama
    close = np.flatnonzero(ph == PH["close"])
    if len(close) and not both[close[-1]]:
        return dict(label="miss", onset=int(close[-1]), feats=feats)
    # 5/6 kayma, dusme
    lift = np.flatnonzero(ph >= PH["lift"])
    if len(lift) and both[lift[0]]:
        idx = lift[lift >= lift[0]]
        lost = ~both[idx] & (G[idx, GI["f_pad1"]] + G[idx, GI["f_pad2"]] < 2 * cfg.f_pad)
        # ardisik lost_steps adim
        run = np.convolve(lost.astype(int), np.ones(cfg.lost_steps, int), "valid") >= cfg.lost_steps
        k = _first(run)
        if k >= 0:
            t = int(idx[k])
            rel = G[:, [GI["rel_x"], GI["rel_y"], GI["rel_z"]]]
            slid = float(np.linalg.norm(rel[max(t - 1, lift[0])] - rel[lift[0]]))
            feats["rel_slide_before_loss"] = slid
            return dict(label="slip" if slid > cfg.slip_thresh else "drop", onset=t, feats=feats)
    return dict(label="other", onset=T - 1, feats=feats)


def step_labels(label: str, onset: int, T: int):
    """Adim basina etiket indeksi: onset oncesi normal (0), sonrasi hata turu."""
    y = np.zeros(T, np.int64)
    if label != "normal" and onset >= 0:
        y[onset:] = TYPES.index(label)
    return y

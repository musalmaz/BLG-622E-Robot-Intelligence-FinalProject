"""Phase 5: offline detection metrics (RQ2).

A monitor yields a per-step class (0 = no failure). An ALARM is raised when the same non-zero class is predicted for
`confirm` consecutive steps (confirmation lowers false alarms); the alarm class/step is the first such confirmation.
  step level    : per-step precision/recall/F1 per class, macro-F1 over classes present, confusion matrix (raw predictions)
  episode level : failure episodes -> detected (alarm at/after onset-`early`), correct type, detection delay (steps after onset);
                  premature alarm (before onset-early) counts as a false alarm; normal episodes -> false-alarm rate
"""
from __future__ import annotations

import numpy as np

from .dataset import CLASSES

K = len(CLASSES)


def confirm_alarm(pred: np.ndarray, confirm: int):
    """-> (step, class) of the first confirmed alarm or (-1, 0)."""
    run, last = 0, 0
    for t, c in enumerate(pred):
        if c != 0 and c == last:
            run += 1
        else:
            run = 1 if c != 0 else 0
        last = c
        if run >= confirm:
            return t, int(c)
    return -1, 0


def confusion(y, p):
    m = np.zeros((K, K), np.int64)
    np.add.at(m, (y, p), 1)
    return m


def f1_class(y, p, c):
    tp = np.sum((y == c) & (p == c)); fp = np.sum((y != c) & (p == c)); fn = np.sum((y == c) & (p != c))
    return 2 * tp / max(2 * tp + fp + fn, 1)


def evaluate(episodes, preds, confirm=3, early=5, fs=20):
    y = np.concatenate([e["y"] for e in episodes]); p = np.concatenate(preds)
    cm = confusion(y, p)
    f1 = {CLASSES[c]: float(f1_class(y, p, c)) for c in range(K)}
    present = [c for c in range(1, K) if np.sum(y == c) > 0]
    out = dict(step_f1=f1, step_macro_f1_fail=float(np.mean([f1[CLASSES[c]] for c in present])),
               step_confusion=cm.tolist(), n_steps=int(len(y)))
    delays, detected, correct, premature, normal_alarm = [], 0, 0, 0, 0
    n_fail = n_norm = 0
    ecm = np.zeros((K, K + 1), np.int64)          # rows true class, cols alarm class (last col = no alarm)
    for e, pr in zip(episodes, preds):
        t, c = confirm_alarm(pr, confirm)
        if e["label"] == 0:
            n_norm += 1
            normal_alarm += t >= 0
            ecm[0, c if t >= 0 else K] += 1
            continue
        n_fail += 1
        if t >= 0 and t < e["onset"] - early:
            premature += 1
            ecm[e["label"], c] += 1
            continue
        if t >= 0:
            detected += 1
            correct += c == e["label"]
            delays.append(max(t - e["onset"], 0))
            ecm[e["label"], c] += 1
        else:
            ecm[e["label"], K] += 1
    out.update(n_fail=n_fail, n_normal=n_norm, detect_rate=detected / max(n_fail, 1),
               type_acc_given_detected=correct / max(detected, 1), correct_rate=correct / max(n_fail, 1),
               premature_rate=premature / max(n_fail, 1), false_alarm_rate=normal_alarm / max(n_norm, 1),
               delay_median_s=float(np.median(delays) / fs) if delays else None,
               delay_p90_s=float(np.percentile(delays, 90) / fs) if delays else None, episode_confusion=ecm.tolist())
    pc = {}
    for c in range(1, K):
        idx = [i for i, e in enumerate(episodes) if e["label"] == c]
        if idx:
            hits = [confirm_alarm(preds[i], confirm) for i in idx]
            ok = [h[0] >= episodes[i]["onset"] - early and h[1] == c for h, i in zip(hits, idx)]
            pc[CLASSES[c]] = dict(n=len(idx), recall=float(np.mean(ok)))
    out["per_class_episode_recall"] = pc
    return out

import numpy as np

from thinobj.data.signals import X_NAMES, XI
from thinobj.monitor.dataset import WINDOW, step_features, windows
from thinobj.monitor.metrics import confirm_alarm, evaluate
from thinobj.monitor.rules import RuleMonitor


def _episode(T=60):
    X = np.zeros((T, len(X_NAMES)), np.float32)
    X[:, XI["p_valid"]] = 1
    X[:, XI["p_fresh"]] = 1
    X[:, XI["p_y"]] = 0.25
    X[:, XI["p_thick"]] = 0.005
    X[:, XI["p_edge_dist"]] = 0.05
    X[:, XI["eef_y"]] = 0.35
    return X


def test_confirm_alarm():
    assert confirm_alarm(np.array([0, 1, 0, 1, 1, 1, 0]), 3) == (5, 1)
    assert confirm_alarm(np.array([0, 1, 2, 1, 2]), 2) == (-1, 0)


def test_features_nan_free_and_windows():
    X = _episode(); X[:5, XI["p_valid"]] = 0; X[:5, XI["p_y"]] = np.nan
    f = step_features(X)
    assert np.isfinite(f).all()
    w = windows(dict(feat=f))
    assert w.shape == (len(X), WINDOW, f.shape[1])
    assert np.allclose(w[10, -1], f[10]) and np.allclose(w[0, 0], f[0])      # causal, padded with the first row


def test_rule_overshoot_when_object_lost():
    X = _episode(); X[10:, XI["p_fresh"]] = 0
    p = RuleMonitor().predict_episode(dict(raw=X))
    assert (p[:20] == 0).all() and p[-1] == 2


def test_rule_no_contact_after_two_sweeps_and_reset_when_object_moves():
    X = _episode(150)
    path = np.tile(np.r_[np.linspace(0.15, 0.30, 25), np.linspace(0.30, 0.15, 25)], 3)    # behind -> past, three strokes
    X[:, XI["eef_y"]] = path
    p = RuleMonitor().predict_episode(dict(raw=X))
    assert p[-1] == 1 and p[:25].max() == 0
    X[:, XI["p_y"]] = np.linspace(0.25, 0.40, 150)             # object keeps moving -> a normal push, no alarm
    assert RuleMonitor().predict_episode(dict(raw=X)).max() == 0


def test_evaluate_delay_and_false_alarm():
    y = np.zeros(40, np.int64); y[20:] = 1
    eps = [dict(y=y, label=1, onset=20), dict(y=np.zeros(40, np.int64), label=0, onset=-1)]
    pred = [np.r_[np.zeros(23), np.ones(17)].astype(np.int64), np.zeros(40, np.int64)]
    r = evaluate(eps, pred, confirm=3)
    assert r["detect_rate"] == 1 and r["correct_rate"] == 1 and r["false_alarm_rate"] == 0
    assert abs(r["delay_median_s"] - 5 / 20) < 1e-9

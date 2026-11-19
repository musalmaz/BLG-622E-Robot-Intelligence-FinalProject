#!/usr/bin/env python
"""Phase 5: offline evaluation (RQ2) of the rule-based and learned monitors on val / test_seen / test_unseen.
  python eval_monitor.py --model data/monitor/gru.pt --out results/faz5/monitor_eval.json"""
import argparse
import json
import os
import time

import numpy as np

from thinobj.monitor import metrics
from thinobj.monitor.dataset import CLASSES, load_split
from thinobj.monitor.learned import load
from thinobj.monitor.rules import RuleMonitor

p = argparse.ArgumentParser()
p.add_argument("--model", default="data/monitor/gru.pt")
p.add_argument("--data", default="data/failure", help="failure dataset root")
p.add_argument("--out", default="results/faz5/monitor_eval.json")
p.add_argument("--confirms", default="1,3,5,8")
a = p.parse_args()
confirms = [int(c) for c in a.confirms.split(",")]

tr = load_split("train", a.data)
rule = RuleMonitor()
rule.fit(tr, metrics.f1_class)
print("fitted rule params:", rule.params())
learned, meta = load(a.model)
print("learned:", meta)

res = {"rule_params": rule.params(), "model_meta": meta, "results": {}}
for split in ["val", "test_seen", "test_unseen"]:
    E = load_split(split, a.data)
    for name, mon in [("rule", rule), ("learned", learned)]:
        preds = [mon.predict_episode(e) for e in E]
        for k in confirms:
            r = metrics.evaluate(E, preds, confirm=k)
            res["results"][f"{split}/{name}/confirm{k}"] = r
            print(f"{split:12s} {name:8s} k={k}  macroF1(step) {r['step_macro_f1_fail']:.3f}  detect {r['detect_rate']:.2f} "
                  f"correct {r['correct_rate']:.2f} premature {r['premature_rate']:.2f} false-alarm {r['false_alarm_rate']:.2f} "
                  f"delay med {r['delay_median_s']} s", flush=True)

# streaming == vectorised, and per-step latency (CPU, batch 1) of both monitors
E = load_split("val", a.data)[:5]
mism = 0; n = 0
for e in E:
    learned.reset()
    s = np.array([learned.step(x) for x in e["raw"]])
    v = learned.predict_episode(e)
    mism += int((s != v).sum()); n += len(s)
res["streaming_mismatch_steps"] = f"{mism}/{n}"
for name, mon in [("rule", rule), ("learned", learned)]:
    mon.reset(); xs = E[0]["raw"]; t0 = time.perf_counter()
    for x in xs:
        mon.step(x)
    res[f"latency_ms_{name}"] = (time.perf_counter() - t0) / len(xs) * 1000
print("streaming mismatch", res["streaming_mismatch_steps"], "latency ms/step:", res["latency_ms_rule"], res["latency_ms_learned"])
os.makedirs(os.path.dirname(a.out), exist_ok=True)
json.dump(res, open(a.out, "w"), indent=1)

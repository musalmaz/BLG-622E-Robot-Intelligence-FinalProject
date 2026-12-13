#!/usr/bin/env python
"""Run the repo's monitor tools (train_monitor.py, eval_monitor.py) without MuJoCo/robosuite: only the column names of
thinobj/data/signals.py are needed, so that module is replaced by its name definitions.
  python isaac/mon_tool.py train_monitor.py --data data/failure_isaac --out data/monitor/gru_isaac.pt
"""
import os
import runpy
import sys
import types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def install_signals_stub():
    src = open(os.path.join(ROOT, "thinobj/data/signals.py")).read()
    head = src.split("class StepRecorder")[0]
    head = "\n".join(l for l in head.splitlines() if not l.startswith(("import mujoco", "from robosuite", "from ..perception")))
    mod = types.ModuleType("thinobj.data.signals")
    exec(compile(head, "signals_stub", "exec"), mod.__dict__)
    sys.modules["thinobj.data.signals"] = mod
    return mod


if __name__ == "__main__":
    sys.path.insert(0, ROOT)
    os.chdir(ROOT)
    install_signals_stub()
    script = sys.argv[1]
    sys.argv = sys.argv[1:]
    runpy.run_path(os.path.join(ROOT, script), run_name="__main__")

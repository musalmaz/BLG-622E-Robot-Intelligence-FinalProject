#!/usr/bin/env bash
# pi0.5-DROID (joint position actions) on localhost:8000 for isaac/droid_check.py and isaac/run_vla.py. Setup: docs/isaac_vla_notlar.md.
# MEM: share of the GPU memory JAX takes at once; the simulator needs the rest. WRAP: a program in front of Python (driver libraries).
VLA=${VLA_ROOT:-$HOME/musa_work/vla}
cd "$VLA/openpi" || exit 1
export XLA_PYTHON_CLIENT_MEM_FRACTION=${MEM:-0.5}
exec ${WRAP:-} .venv/bin/python scripts/serve_policy.py --port "${PORT:-8000}" policy:checkpoint --policy.config=pi05_droid_jointpos_polaris \
  --policy.dir="$VLA/checkpoints/pi05_droid_jointpos"

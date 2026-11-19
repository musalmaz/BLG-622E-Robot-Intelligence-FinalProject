"""Pick the headless EGL backend before any test module imports robosuite / mujoco (a module that imports thinobj.env before
thinobj.experiments.runner would otherwise get the default GL backend, and an offscreen mujoco.Renderer then kills the process)."""
import os

os.environ.setdefault("MUJOCO_GL", "egl")

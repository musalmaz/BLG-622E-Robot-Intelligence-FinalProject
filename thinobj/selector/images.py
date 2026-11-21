"""Scene image for the VLM selector: a close view of the object and its surroundings right after reset (the robot is out of the way)."""
from __future__ import annotations

from pathlib import Path

import numpy as np


def render_scene(env, width=512, height=384, distance=0.55, azimuth=60, elevation=-38):
    import mujoco
    m, d = env.sim.model._model, env.sim.data._data
    p = d.xpos[env.cube_body_id]
    r = mujoco.Renderer(m, height, width)
    cam = mujoco.MjvCamera()
    cam.lookat[:] = [p[0], p[1], env.table_z + 0.03]
    cam.distance, cam.azimuth, cam.elevation = distance, azimuth, elevation
    r.update_scene(d, camera=cam)
    img = r.render().copy()
    r.close()
    return img


def save_scene_image(env, path):
    from PIL import Image
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray(np.ascontiguousarray(render_scene(env))).save(path)
    return path

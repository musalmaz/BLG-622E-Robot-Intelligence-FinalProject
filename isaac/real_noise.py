"""Robustness test of the camera-only system: differences between a real cell and the simulator, drawn once per episode from its seed.
  calib   the camera pair stands elsewhere than the robot believes: 3 mm (sd per axis) and 0.3 deg (sd per axis) about its own centre
  image   per camera: brightness +-10 %, colour gains +-3 %, blur sd 0-0.8 px, pixel noise sd 4 / 255
  scene   light 0.4-2 x in intensity and 4000-8000 K, one of four table tops
  sensor  force: offset sd 1.5 N, noise sd 1 N per reading and axis; gripper opening: offset sd 0.2 mm, noise sd 0.05 mm
The robot's own values (rig.cams, rig.R, thresholds) are not told. Used by run_e2e.py --noise. Import after SimulationApp has started."""
import cv2
import numpy as np

from perception import WOOD, REPO

KINDS = ("calib", "image", "scene", "sensor")
FL = REPO.parent / "assets/FlatLab"
TABLES = (WOOD, REPO / "thinobj/env/assets/table_noise.png", FL / "Chessboard/Chessboard4/SubUSDs/textures/Wood_Cherry_Original.jpg",
          FL / "Chessboard/Chessboard4/SubUSDs/textures/Wood_Floor_Light.jpg")


class NoisyRgb:
    """Annotator with the camera's errors. The same rendered image gives the same noisy image (vision_client asks once per new image)."""
    def __init__(self, ann):
        self.ann, self.key, self.val, self.p, self.rng = ann, None, None, None, None

    def draw(self, rng):
        self.key, self.rng = None, np.random.default_rng(int(rng.integers(1 << 31)))
        self.p = (rng.uniform(0.9, 1.1) * rng.uniform(0.97, 1.03, 3), rng.uniform(0.0, 0.8))

    def get_data(self, *a, **k):
        im = np.asarray(self.ann.get_data(*a, **k))
        if self.p is None or im.ndim != 3:
            return im
        h = hash(im.tobytes())
        if h != self.key:
            x = im[..., :3].astype(np.float32) * self.p[0].astype(np.float32)
            if self.p[1] > 0.2:
                x = cv2.GaussianBlur(x, (0, 0), self.p[1])
            x = x + self.rng.normal(0, 4.0, x.shape)
            self.key, self.val = h, np.concatenate([np.clip(x, 0, 255).astype(np.uint8), im[..., 3:]], -1)
        return self.val


class Noise:
    def __init__(self, env, rig, kinds):
        import omni.usd
        from pxr import Usd, UsdLux
        assert set(kinds) <= set(KINDS), kinds
        self.env, self.rig, self.kinds = env, rig, kinds
        self.R0, self.cams0 = rig.R.copy(), dict(rig.cams)      # the true pose is drawn around the calibrated one, not around the corrected one
        self.stage = omni.usd.get_context().get_stage()
        self.f0, self.w0, self.rng = np.zeros(3), 0.0, np.random.default_rng(0)
        if "image" in kinds:                        # before vision_client.attach
            for k in ("left_rgb", "right_rgb"):
                rig.ann[k] = NoisyRgb(rig.ann[k])
        if "scene" in kinds:
            self.lights = [(p, float(UsdLux.LightAPI(p).GetIntensityAttr().Get())) for p in Usd.PrimRange(self.stage.GetPseudoRoot(), Usd.TraverseInstanceProxies())
                           if p.HasAPI(UsdLux.LightAPI) and not p.IsInstanceProxy()]
            print("[noise] lights", [(str(p.GetPath()), i) for p, i in self.lights], flush=True)
        if "sensor" in kinds:
            force, width = env.external_force, env.gripper_width
            env.external_force = lambda: force() + self.f0 + self.rng.normal(0, 1.0, 3)
            import skill_cloth
            vf = skill_cloth.ClothEnv.vertical_force
            skill_cloth.ClothEnv.vertical_force = lambda e: vf(e) + self.f0[2] + self.rng.normal(0, 1.0)
            env.gripper_width = lambda: max(width() + self.w0 + self.rng.normal(0, 5e-5), 0.0)

    def draw(self, seed):
        """New errors for the episode -> what was drawn (for the result row). Each kind has its own stream: the same with or without the others."""
        from pxr import Gf, UsdGeom, UsdLux, UsdShade
        out = {}
        g = {k: np.random.default_rng([seed, i]) for i, k in enumerate(KINDS)}
        if "calib" in self.kinds:
            t, w = g["calib"].normal(0, 0.003, 3), g["calib"].normal(0, np.deg2rad(0.3), 3)
            c = np.mean([p for _, p in self.cams0.values()], 0)
            E = cv2.Rodrigues(w)[0]
            for path, p in self.cams0.values():
                R, q, M = E @ self.R0, c + E @ (np.asarray(p) - c) + t, Gf.Matrix4d(1.0)
                for i in range(3):
                    M.SetRow(i, Gf.Vec4d(*map(float, R[:, i]), 0.0))
                M.SetRow(3, Gf.Vec4d(*map(float, q), 1.0))
                UsdGeom.Xformable(self.stage.GetPrimAtPath(path)).GetOrderedXformOps()[0].Set(M)
            out.update(calib_mm=(1000 * t).round(2).tolist(), calib_deg=np.rad2deg(w).round(3).tolist())
        if "image" in self.kinds:
            for k in ("left_rgb", "right_rgb"):
                self.rig.ann[k].draw(g["image"])
            out["gain"] = [self.rig.ann[k].p[0].round(3).tolist() for k in ("left_rgb", "right_rgb")]
        if "scene" in self.kinds:
            k, T, i = float(np.exp(g["scene"].uniform(np.log(0.4), np.log(2.0)))), float(g["scene"].uniform(4000, 8000)), int(g["scene"].integers(len(TABLES)))
            for p, v in self.lights:
                a = UsdLux.LightAPI(p)
                a.CreateIntensityAttr().Set(v * k)
                a.CreateEnableColorTemperatureAttr().Set(True)
                a.CreateColorTemperatureAttr().Set(T)
            UsdShade.Shader(self.stage.GetPrimAtPath("/World/TableVis/wood/tex")).GetInput("file").Set(str(TABLES[i]))
            out.update(light=round(k, 2), kelvin=round(T), table=i)
        if "sensor" in self.kinds:
            self.f0, self.w0, self.rng = g["sensor"].normal(0, 1.5, 3), float(g["sensor"].normal(0, 2e-4)), g["sensor"]
            out.update(force_offset=self.f0.round(2).tolist(), width_offset_mm=round(1000 * self.w0, 3))
        return out

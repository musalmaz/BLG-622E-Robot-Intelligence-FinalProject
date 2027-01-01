"""DROID robot (Franka Panda + Robotiq 2F-85, one side camera, one wrist camera) for a policy trained on DROID, e.g. pi0.5-DROID.

Robot model, drives, camera poses, 15 Hz joint position actions and the 8-step open loop come from https://github.com/arhanjain/sim-evals
(Isaac Lab 2.2 / Isaac Sim 5.0), rebuilt on the plain Isaac Sim 6.2 API. Policy server: tools/run_pi05_server.sh.
Import after SimulationApp has started.
"""
import os
import sys

import numpy as np
import omni.replicator.core as rep
import omni.usd
from isaacsim.core.experimental.prims import Articulation, RigidPrim
from pxr import Gf, PhysxSchema, Sdf, Usd, UsdGeom, UsdPhysics

VLA = os.path.expanduser(os.environ.get("VLA_ROOT", "~/musa_work/vla"))
ASSETS = VLA + "/sim-evals/assets"
sys.path += [VLA + "/openpi/packages/openpi-client/src", VLA + "/client_pkgs"]       # client_pkgs: msgpack
ROBOT_USD = ASSETS + "/franka_robotiq_2f_85_flattened.usd"
GRIPPER = "/Gripper/Robotiq_2F_85"
HOME = np.array([0.0, -np.pi / 5, 0.0, -4 * np.pi / 5, 0.0, 3 * np.pi / 5, 0.0])
CLOSED = np.pi / 4                # finger_joint
POLICY_HZ = 15
OPEN_LOOP = 8                     # actions of a chunk executed before the next query
W, H = 1280, 720
SIDE_CAM = ((0.05, 0.57, 0.66), (-0.393, -0.195, 0.399, 0.805), 2.1)          # position, quaternion wxyz (camera looks along -z), focal length
WRIST_CAM = ((0.011, -0.031, -0.074), (-0.420, 0.570, 0.576, -0.409), 2.8)


def _camera(path, pos, quat, focal):
    cam = UsdGeom.Camera.Define(omni.usd.get_context().get_stage(), path)
    for name, v in (("FocalLength", focal), ("FocusDistance", 28.0), ("HorizontalAperture", 5.376), ("VerticalAperture", 3.024)):
        getattr(cam, f"Create{name}Attr")(v)
    cam.CreateClippingRangeAttr(Gf.Vec2f(0.01, 1e6))
    x = UsdGeom.Xformable(cam)
    x.ClearXformOpOrder()
    q = np.asarray(quat, float) / np.linalg.norm(quat)
    x.AddTranslateOp().Set(Gf.Vec3d(*pos))
    x.AddOrientOp(UsdGeom.XformOp.PrecisionDouble).Set(Gf.Quatd(float(q[0]), *map(float, q[1:])))
    a = rep.AnnotatorRegistry.get_annotator("rgb")
    a.attach([rep.create.render_product(path, (W, H))])
    return a


class Droid:
    """The robot prim already references ROBOT_USD at `path` (see add); `base` = Xform that carries the side camera in the base frame."""

    @staticmethod
    def add(path, pos=(0, 0, 0), yaw=0.0):
        stage = omni.usd.get_context().get_stage()
        prim = stage.DefinePrim(path, "Xform")
        prim.GetReferences().AddReference(ROBOT_USD)
        x = UsdGeom.Xformable(prim)
        x.ClearXformOpOrder()
        x.AddTranslateOp(UsdGeom.XformOp.PrecisionDouble, "droid").Set(Gf.Vec3d(*map(float, pos)))
        x.AddRotateZOp(UsdGeom.XformOp.PrecisionDouble, "droid").Set(float(np.degrees(yaw)))

    def __init__(self, path, pos=(0, 0, 0), yaw=0.0):
        self.path = path
        stage = omni.usd.get_context().get_stage()
        for p in Usd.PrimRange(stage.GetPrimAtPath(path)):
            if p.HasAPI(UsdPhysics.RigidBodyAPI):
                b = PhysxSchema.PhysxRigidBodyAPI.Apply(p)
                b.CreateDisableGravityAttr(True)
                b.CreateMaxDepenetrationVelocityAttr(5.0)
            if p.HasAPI(UsdPhysics.ArticulationRootAPI):
                a = PhysxSchema.PhysxArticulationAPI.Apply(p)
                a.CreateEnabledSelfCollisionsAttr(False)
                a.CreateSolverPositionIterationCountAttr(64)
                a.CreateSolverVelocityIterationCountAttr(0)
        holder = UsdGeom.Xform.Define(stage, path + "_cams")
        holder.AddTranslateOp().Set(Gf.Vec3d(*map(float, pos)))
        holder.AddRotateZOp().Set(float(np.degrees(yaw)))
        self.side = _camera(path + "_cams/side", *SIDE_CAM)
        self.wrist = _camera(path + GRIPPER + "/base_link/wrist_cam", *WRIST_CAM)

    def start(self):
        """After world.reset(): views, drives, home pose."""
        self.art = Articulation(self.path)
        self.base_link = RigidPrim(self.path + GRIPPER + "/base_link")
        names = list(self.art.dof_names)
        self.arm = [names.index(f"panda_joint{i}") for i in range(1, 8)]
        self.finger = names.index("finger_joint")
        kp, kd = (g.numpy().copy() for g in self.art.get_dof_gains())
        kp[0, self.arm], kd[0, self.arm] = 400.0, 80.0
        self.art.set_dof_gains(kp, kd)
        mx = self.art.get_dof_max_efforts().numpy().copy()
        mx[0, self.arm] = [87.0] * 4 + [12.0] * 3
        self.art.set_dof_max_efforts(mx)
        q = np.zeros((1, len(names)), np.float32)
        q[0, self.arm] = HOME
        self.art.set_dof_positions(q)
        self.art.set_dof_position_targets(q)
        self.target = q

    def joints(self):
        return self.art.get_dof_positions().numpy()[0]

    def images(self):
        return tuple(np.asarray(a.get_data())[..., :3].copy() for a in (self.side, self.wrist))

    def act(self, action):
        self.target[0, self.arm] = action[:7]
        self.target[0, self.finger] = CLOSED if action[7] > 0.5 else 0.0
        self.art.set_dof_position_targets(self.target[:, self.arm + [self.finger]], dof_indices=self.arm + [self.finger])

    def opening(self):
        """Distance between the finger pads (m): 85 mm open, 0 at finger_joint ~0.8."""
        return float(0.085 * max(0.0, 1 - self.joints()[self.finger] / 0.80))


class Policy:
    """openpi websocket client with the sim-evals observation keys."""

    def __init__(self, host="localhost", port=8000):
        from openpi_client import image_tools, websocket_client_policy
        self.resize = image_tools.resize_with_pad
        self.client = websocket_client_policy.WebsocketClientPolicy(host, port)
        self.reset()

    def reset(self):
        self.chunk, self.k, self.view = None, 0, None

    def __call__(self, robot, prompt):
        side, wrist = (self.resize(im, 224, 224) for im in robot.images())
        self.view = np.concatenate([side, wrist], 1)
        if self.chunk is None or self.k >= OPEN_LOOP:
            q = robot.joints()
            self.chunk = self.client.infer({
                "observation/exterior_image_1_left": side, "observation/wrist_image_left": wrist,
                "observation/joint_position": q[robot.arm].astype(np.float32),
                "observation/gripper_position": np.array([np.clip(q[robot.finger] / CLOSED, 0, 1)], np.float32), "prompt": prompt})["actions"]
            self.k = 0
        self.k += 1
        return self.chunk[self.k - 1]

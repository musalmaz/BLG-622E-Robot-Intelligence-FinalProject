"""Robot side of the skills, without a simulator: what the robot measures, decides and commands. The hardware is one object, `arm` (class Arm);
the cameras are one object, `rig` (perception.StereoRig in Isaac, LiveRig here). isaac/skill_c.py ThinEdgeEnv = RobotCell + Isaac Sim (its arm,
the scene, and the true object state for scoring). What only the simulator knows is "unknown" here (nan, 0, empty): run_e2e.py --blind gives
the skills these answers in the simulator too, to prove that no decision needs the truth."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from pen_reach import fk

TCP_OFFSET = 0.1034   # hand origin -> TCP along hand z (m); the finger tips end 9 mm further (measured: 0.1123)
FINGER_OPEN = 0.04

# ------------------------------------------------------------------------------------------------ math
def quat_to_R(q):
    w, x, y, z = q
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
                     [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
                     [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)]])


def rotz(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


def rot_error(R_goal, R_cur):
    """Axis-angle vector of R_goal @ R_cur.T (world frame)."""
    Re = R_goal @ R_cur.T
    ang = np.arccos(np.clip((np.trace(Re) - 1) / 2, -1, 1))
    if ang < 1e-6:
        return np.zeros(3)
    v = np.array([Re[2, 1] - Re[1, 2], Re[0, 2] - Re[2, 0], Re[1, 0] - Re[0, 1]])
    if np.pi - ang < 1e-3:                          # near 180 deg: axis from the symmetric part
        A = (Re + np.eye(3)) / 2
        axis = A[:, int(np.argmax(np.diag(A)))]
        return ang * axis / np.linalg.norm(axis)
    return ang * v / (2 * np.sin(ang))


# ------------------------------------------------------------------------------------------------ object state
@dataclass
class ObjectState:
    """Same interface as thinobj/perception/state.py."""
    pos: np.ndarray
    yaw: float
    thickness: float
    size: tuple                 # box: (half_x, half_y); disk: (radius,)
    edge_y: float
    table_z: float
    shape: str = "box"
    extra: dict = field(default_factory=dict)

    def upper_y(self, x):
        if self.shape == "disk":
            r, dx = self.size[0], x - self.pos[0]
            return None if abs(dx) > r else float(self.pos[1] + np.sqrt(r * r - dx * dx))
        hx, hy = self.size
        c, s = np.cos(self.yaw), np.sin(self.yaw)
        pts = np.array([[sx * hx, sy * hy] for sx, sy in ((1, 1), (-1, 1), (-1, -1), (1, -1))])
        pts = pts @ np.array([[c, s], [-s, c]]) + self.pos[:2]
        best = None
        for i in range(4):
            (x0, y0), (x1, y1) = pts[i], pts[(i + 1) % 4]
            if x0 == x1 or not (min(x0, x1) - 1e-12 <= x <= max(x0, x1) + 1e-12):
                continue
            y = y0 + (y1 - y0) * (x - x0) / (x1 - x0)
            best = y if best is None else max(best, y)
        return best

    def back_at(self, x):
        """Distance from the centre to the back face along the line at x (where a pusher at x makes contact)."""
        u = self.upper_y(2 * self.pos[0] - x)          # point symmetry: lower_y(x) = 2*cy - upper_y(2*cx - x)
        return self.back_extent() if u is None else float(u - self.pos[1])

    def back_extent(self):
        if self.shape == "disk":
            return float(self.size[0])
        hx, hy = self.size
        return float(hx * abs(np.sin(self.yaw)) + hy * abs(np.cos(self.yaw)))

    def best_pinch(self, half_window=0.006, n=200):
        ext = max(self.size) * 1.5
        xs = np.linspace(self.pos[0] - ext, self.pos[0] + ext, n)
        depth = np.full(n, -1.0)
        for i, x in enumerate(xs):
            vals = [self.upper_y(x + dx) for dx in np.linspace(-half_window, half_window, 5)]
            if all(v is not None for v in vals):
                depth[i] = min(vals) - self.edge_y
        i = int(np.argmax(depth))
        return float(xs[i]), float(depth[i])

class Arm:
    """What a robot driver must provide. World frame: x along the free table edge, y towards it, z up; metres, N, rad. One call of wait() is one
    control period (cfg.control_hz, 20 Hz). A Franka driver gives joints(), command(), grip_effort(), wait() and external_force(); the hand pose
    and the Jacobian follow from the joints (Panda kinematics, cfg.robot_base and robot_yaw_deg as in isaac/pen_reach.py)."""
    def joints(self):
        """-> 9 values: 7 joint angles (rad), 2 finger positions (m, 0 = closed)"""
        raise NotImplementedError

    def command(self, q):
        """Position targets for the same 9 values"""
        raise NotImplementedError

    def grip_effort(self, newton):
        """Force limit of each finger"""
        raise NotImplementedError

    def wait(self):
        """Until the end of the control period"""
        raise NotImplementedError

    def external_force(self):
        """Contact force on the arm (3, world frame), from the joint torques; an offset and noise are expected (RobotCell.tare, felt)"""
        raise NotImplementedError

    base = None                                              # (position, yaw rad) of the robot base; None: pen_reach.BASE

    def _fk(self):
        return fk(self.joints()[:7], self.base)

    def hand_pose(self):
        """-> position of the panda_hand origin, rotation"""
        p, R, _ = self._fk()
        return p - R[:, 2] * TCP_OFFSET, R

    def jacobian(self):
        """6 x 7 at the hand origin, world frame"""
        p, R, J = self._fk()
        return np.vstack([J[:3] - np.cross(J[3:].T, R[:, 2] * TCP_OFFSET).T, J[3:]])


class RobotCell:
    """The robot at its table. Needs self.arm and cfg (skill_c.Cfg)."""
    obj_info: dict = {}                                      # simulator only: what stands in the scene (written to the result rows)

    def __init__(self, cfg, arm):
        self.cfg, self.arm = cfg, arm
        self.edge_y, self.dt = cfg.table_size[1] / 2, 1.0 / cfg.control_hz
        self.base_xy = np.array(cfg.robot_base[:2])
        self.SENSORS = True
        self.begin()

    def begin(self):
        """Counters and peaks of a new episode"""
        self.q_cmd = np.asarray(self.joints(), float).copy()
        self.air, self.steps = 0, 0
        self.safety_reason, self.f_table_peak, self.f_other_peak = "", 0.0, 0.0
        self.grip_air, self._grip_z, self.f_ext_peak, self.f_ext = 0, None, 0.0, 0.0
        self._viol, self.f_spikes, self.f_buf = 0, 0, []
        self.hold_needed = int(round(self.cfg.hold_time_s * self.cfg.control_hz))

    def reset(self, seed=0, asset=None):
        """A real scene is set up by hand: only the episode counters"""
        self.begin()
        return self

    # ---------------------------------------------------------------- what only a simulator knows
    def object_state(self):
        nan = float("nan")
        return ObjectState(pos=np.full(3, nan), yaw=nan, thickness=nan, size=(nan, nan), edge_y=self.edge_y, table_z=self.cfg.table_z, shape="box",
                           extra=dict(h_e=nan))

    def object_height(self):
        return float("nan")

    def object_tilt(self):
        """deg from lying flat"""
        return float("nan")

    def pen_z(self):
        return float("nan")

    def object_force(self):
        return float("nan")

    def contact_forces(self):
        return float("nan"), float("nan")

    def success(self):
        """Scoring; without a simulator the robot's own belief"""
        return self.believes_success()

    def _score(self):
        """After every control step, before the robot's own bookkeeping"""

    # ---------------------------------------------------------------- measured
    def joints(self):
        return self.arm.joints()

    def tcp(self):
        p, R = self.arm.hand_pose()
        return p + R[:, 2] * TCP_OFFSET, R, p

    def gripper_width(self):
        q = self.joints()
        return float(q[7] + q[8])

    # ---------------------------------------------------------------- what the robot can know (SENSORS, isaac/run_e2e.py --vision)
    SENSORS = False              # True (always, without a simulator): decisions from the gripper opening, the hand height and the total contact force; success() only scores
    F_EXT_MAX = 120.0            # N, SENSORS: safety stop on the total vertical force (the split into table and object is not measurable)
    GRIP_MIN_W = 0.001           # opening of a closed gripper below this: nothing between the fingers

    def _sense(self, grip):
        """After every control step: the hand holds something (opening) and has risen since the gripper closed -> steps in a row"""
        z = self.tcp()[0][2]
        if grip <= 0 or getattr(self, "_grip_z", None) is None:
            self._grip_z = z
        self.grip_air = self.grip_air + 1 if grip > 0 and self.gripper_width() > self.GRIP_MIN_W and z - self._grip_z > self.cfg.lift_height else 0
        v = self.external_force()
        self.f_buf = (getattr(self, "f_buf", []) if self.steps > 1 else [])[-9:] + [v]
        if len(self.f_buf) == 1:
            self.f_zero = np.zeros(3)
        f = abs(float((v - self.f_zero)[2]))
        self.f_ext_peak = max(self.f_ext_peak, min(f, self.f_ext))          # over two control steps in a row, as the safety limits
        self.f_ext = f

    def external_force(self):
        """Total contact force on the arm (N, world): what the joint torques of a real robot give. Not split into table and object; the
        two fingers' squeeze cancels."""
        return self.arm.external_force()

    def vertical_force(self):
        return float(self.external_force()[2])

    def tare(self):
        """Call with the hand in free space: the mean of the last 10 force readings is the sensor's offset from now on"""
        if self.SENSORS and len(getattr(self, "f_buf", [])) == 10:
            self.f_zero = np.mean(self.f_buf, 0)

    def felt(self):
        """Contact force (N) without the offset, mean of the last 3 control steps: the estimate of a real arm is off by 1-3 N and noisy"""
        return np.mean(self.f_buf[-3:], 0) - self.f_zero

    def lifted(self):
        """Decision: is the object off its support now?"""
        return self.grip_air > 0 if self.SENSORS else self.object_height() > self.cfg.lift_height

    def believes_success(self):
        return self.grip_air >= self.hold_needed if self.SENSORS else self.success()

    def touching(self, limit):
        if self.SENSORS:
            return float(np.linalg.norm(self.felt())) > limit
        return self.object_force() > limit or self.contact_forces()[0] > limit

    def _check_safety(self):
        self._stop_if("total_force" if self.f_ext > self.F_EXT_MAX else "")

    def _stop_if(self, why):
        self._viol = self._viol + 1 if why else 0
        if why:
            self.f_spikes = getattr(self, "f_spikes", 0) + (self._viol == 1)
        if not self.safety_reason and why and self._viol >= self.cfg.safety_persist:
            self.safety_reason = why

    # ---------------------------------------------------------------- control
    def step(self, pos, R, grip, speed=1.0):
        """One 20 Hz control step towards TCP pose (pos, R); grip > 0 closes. Returns (|ep|, |er|) before the step."""
        c = self.cfg
        tcp, Rc, hand_p = self.tcp()
        ep = np.asarray(pos) - tcp
        er = rot_error(R, Rc)
        # the equivalent robosuite OSC action of thinobj/control/arm.py (kp 10, kr 3, rot_speed 0.25, base frame): an input of
        # the learned monitor (I4). Not used for control here
        Rb_T = rotz(np.deg2rad(c.robot_yaw_deg)).T
        self.last_act = np.concatenate([Rb_T @ np.clip(10.0 * ep, -speed, speed),
                                        Rb_T @ np.clip(3.0 * er, -0.25, 0.25), [float(grip)]])
        v = c.kp * ep
        nv = np.linalg.norm(v)
        vmax = speed * c.v_max
        if nv > vmax:
            v *= vmax / nv
        w = c.kr * er
        nw = np.linalg.norm(w)
        if nw > c.w_max:
            w *= c.w_max / nw
        J = self.arm.jacobian()                             # hand origin, world frame
        r = tcp - hand_p
        Jv = J[:3] + np.cross(J[3:].T, r).T                 # v_tcp = v_hand + w x r, per joint column
        Jt = np.vstack([Jv, J[3:]])
        lam = c.ik_damping
        Jpinv = Jt.T @ np.linalg.inv(Jt @ Jt.T + lam * lam * np.eye(6))
        dq = Jpinv @ np.concatenate([v, w])
        q = self.joints()[None]
        if c.k_null > 0:                         # optional pull of the redundant motion towards the home posture (off by default:
            dq += (np.eye(7) - Jpinv @ Jt) @ (c.k_null * (np.asarray(c.home_q) - q[0, :7]))   # it broke the reorientation in align)
        tgt = q.copy()
        if c.integrate:
            # integrated joint command (integral action, no gravity sag), kept within q_lead of the measured joints.
            # Tried on 5 mm, 30 seeds: 5/30 (faster tracking overshot the push to 17-24 mm and broke insert/close); off by default.
            self.q_cmd[:7] = np.clip(self.q_cmd[:7] + dq * self.dt, q[0, :7] - c.q_lead, q[0, :7] + c.q_lead)
            tgt[0, :7] = self.q_cmd[:7]
        else:
            # offset from the measured joints (no integral action: the hand sags 1-4 mm under gravity; tolerances allow for it)
            tgt[0, :7] += dq * self.dt
        tgt[0, 7:] = 0.0 if grip > 0 else getattr(self, "open_target", FINGER_OPEN)     # partial opening: rim lift (skills_ab.py)
        eff = c.grip_force * float(np.clip(grip, 0.05, 1.0)) if grip > 0 else c.grip_force
        if eff != getattr(self, "_grip_eff", c.grip_force):
            self.arm.grip_effort(eff)
        self._grip_eff = eff
        self.arm.command(tgt[0])
        self.arm.wait()
        self.steps += 1
        self._score()
        self._sense(grip)
        if c.safety:
            self._check_safety()
        return float(np.linalg.norm(ep)), float(np.linalg.norm(er))

    def home_joints(self, n=60):
        """Retry posture reset (used by skills_ab.backoff): joint-space ramp back to home_q, then settle. Retrying from the backoff
        pose, the DLS IK carried the posture of the failed attempt: holding xy at the cloth (y 0.196, 52 cm from the base) the hand
        slid 4 cm away from the base during the descent and hit the table (130-220 N; 16/50 perturb_loop episodes were safety
        stops). From home_q the same target is reached as in the nominal runs."""
        q0 = self.joints().copy()
        q1 = q0.copy()
        q1[:7] = self.cfg.home_q
        q1[7:] = FINGER_OPEN
        for k in range(n + 15):
            a = min(1.0, (k + 1) / n)
            a = a * a * (3 - 2 * a)
            self.arm.command(q0 + a * (q1 - q0))
            self.arm.wait()
            self.steps += 1
            if self.cfg.safety:
                self._check_safety()
            yield
        self.q_cmd = q1.copy()

    def yawed(self, R, target_xy):
        d = np.asarray(target_xy, float) - self.base_xy
        psi = np.arctan2(d[0], -d[1])
        return rotz(psi) @ R


class LiveRig:
    """Stereo rig from any image source: grab() -> (left, right) rgb uint8 images of a rectified pair (StereoSetup s: size, field of view, baseline,
    calibrated pose). Same interface as perception.StereoRig after vision_client.attach."""
    class _Rgb:
        def __init__(self, rig, k):
            self.rig, self.k = rig, k

        def get_data(self):
            return self.rig.frame[self.k]

    def __init__(self, env, s, grab):
        from perception import look_at_frame
        self.env, self.s, self.grab = env, s, grab
        self.R = look_at_frame(s.pos, s.target)
        self.f_px = 0.5 * s.height / np.tan(np.deg2rad(s.fovy_deg) / 2)
        self.cams = {k: (k, np.asarray(s.pos, float) + sgn * s.baseline / 2 * self.R[:, 0]) for k, sgn in (("left", -1), ("right", 1))}
        self.frame = grab()
        self.ann = dict(left_rgb=self._Rgb(self, 0), right_rgb=self._Rgb(self, 1))

    def capture(self, frames=1):
        self.frame = self.grab()
        seg = self.ann["instance_id_segmentation"].get_data()
        ids = [int(i) for i, p in seg["info"]["idToLabels"].items() if str(p).startswith("/World/Thin")]
        return self.frame[0].copy(), self.frame[1].copy(), np.ones(self.frame[0].shape[:2]), np.isin(np.asarray(seg["data"]), ids)

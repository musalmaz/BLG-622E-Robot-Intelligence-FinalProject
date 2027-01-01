"""Camera-only scene perception: replaces the simulator's segmentation of a StereoRig by the masks of tools/vision_server.py, computed from the
rgb images. The annotators are swapped, so classify / perceive / the skills read these masks through their unchanged code."""
import io
import json
import urllib.request
import uuid

import numpy as np

URL = "http://127.0.0.1:18765"
LOCATE = "scene"                                                # who finds the object (isaac/run_e2e.py --locate): "scene", "vlm" or "" (the detector)
SELECT = "vlm"                                                  # who chooses the skill: "vlm" (tools/vlm_select.py) or "rule" (isaac/run_e2e.py --select)
COMMAND = ""                                                    # what the user said (--command): goes in front of the VLM's questions; "" = nothing said
LABELS = {"0": "BACKGROUND", "1": "/World/Thin", "2": "/World/Holder"}


def _post(path, data, **headers):
    with urllib.request.urlopen(urllib.request.Request(URL + path, data, headers), timeout=300) as r:
        return r.read()


def _object(seg):
    return np.isin(np.asarray(seg["data"]), [int(i) for i, p in seg["info"]["idToLabels"].items() if str(p).startswith("/World/Thin")])


def table_mask(rig, side):
    """Pixels whose ray meets the table top (size and place of the table and the camera pose as calibrated)"""
    from perception import backproject
    s, c, p = rig.s, rig.env.cfg, np.asarray(rig.cams[side][1])
    d = backproject(np.ones((s.height, s.width)), rig.R, np.zeros(3), rig.f_px, s.height, s.width)
    t = (c.table_z - p[2]) / np.where(d[..., 2] < -1e-6, d[..., 2], np.nan)
    q = p[:2] + t[..., None] * d[..., :2]
    return (np.abs(q[..., 0]) <= c.table_size[0] / 2) & (np.abs(q[..., 1]) <= c.table_size[1] / 2)


class RgbSeg:
    """Same interface as the instance_id_segmentation annotator; one request per new image."""
    def __init__(self, rig, side, left=None):
        rgb_ann, self.side, self.track = rig.ann[side + "_rgb"], side, ""
        self.rgb, self.left, self.key, self.val, self.info, self.mode = rgb_ann, left, None, None, {}, ""
        self.sim, self.ious = None, []
        self.table = np.packbits(table_mask(rig, side)).tobytes()

    def get_data(self):
        im = np.ascontiguousarray(np.asarray(self.rgb.get_data())[..., :3])
        k = hash(im.tobytes())
        if k != self.key:
            left = self.left or self
            if self.left is not None and not left.mode:
                left.get_data()
            mode = left.mode                               # one class per episode, from its first left image (start_episode clears it)
            z = np.load(io.BytesIO(_post("/seg", im.tobytes() + self.table, **{"X-Shape": f"{im.shape[0]},{im.shape[1]}", "X-Mode": mode, "X-Track": self.track, "X-Locate": LOCATE, "X-Command": COMMAND})))
            self.key, self.val = k, dict(data=z["ids"].astype(np.uint32), info=dict(idToLabels=LABELS))
            if self.left is None and not self.mode and str(z["cls"]) != "none":
                self.mode = str(z["cls"])
            if self.sim is not None:                       # scoring only: every mask of the episode against the simulator's
                t = _object(self.sim.get_data())
                m = z["ids"] == 1
                # -1: the object is not in the image (fell, or hidden) but a mask was given; 1: neither
                self.ious.append(round(float((m & t).sum() / max((m | t).sum(), 1)), 3) if t.sum() >= 50 else -1.0 if m.sum() >= 50 else 1.0)
            self.info = dict(cls=str(z["cls"]), word=str(z["word"]), score=float(z["score"]))
        return self.val


def start_episode(rig):
    a = rig.ann["instance_id_segmentation"]
    b = rig.ann["right_seg"]
    u = uuid.uuid4().hex                                       # the server tracks the object of the first image under this id
    a.mode, a.key, a.ious, a.track, b.key, b.track = "", None, [], u + "/left", None, u + "/right"


def attach(rig):
    rig.sim_seg = rig.ann.get("instance_id_segmentation")       # kept for scoring the masks only; none without a simulator
    rig.ann["instance_id_segmentation"] = RgbSeg(rig, "left")
    rig.ann["instance_id_segmentation"].sim = rig.sim_seg
    rig.ann["right_seg"] = RgbSeg(rig, "right", rig.ann["instance_id_segmentation"])


def select_skill(rig, mask):
    """The VLM's log probability of the skills L (over the table edge), B (out of the holder), G (cloth)"""
    return _ask(rig, mask, "/select")["p"]


def is_cloth(rig, mask):
    return _ask(rig, mask, "/cloth")["margin"]


def _ask(rig, mask, path):
    im = np.asarray(rig.ann["left_rgb"].get_data())[..., :3]
    b = io.BytesIO()
    np.savez_compressed(b, rgb=im, mask=mask)
    return json.loads(_post(path, b.getvalue(), **{"X-Command": COMMAND}))

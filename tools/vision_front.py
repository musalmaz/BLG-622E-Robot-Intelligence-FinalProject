"""Real-camera front end: open-vocabulary detector (Grounding DINO tiny) + SAM 2.1 small, from rgb only. Replaces the simulator's object
segmentation, fixture identity and deformable-body flag (isaac/e2e.py classify). Weights: ~/musa_work/vision_models (Apache-2.0)."""
import os
import re

import cv2
import numpy as np
import torch
from PIL import Image
from transformers import AutoModelForZeroShotObjectDetection, AutoProcessor, Sam2Model, Sam2Processor, Sam2VideoModel, Sam2VideoProcessor

ROOT = os.path.expanduser("~/musa_work/vision_models")
HOLDER = ("mug", "cup")
CLOTH = ("cloth", "towel", "fabric", "scarf")
PEN = ("pen", "pencil", "marker")
RIGID = ("book", "magazine", "box", "clock", "disk", "keyboard", "laptop", "picture frame", "board", "plate", "small flat object")
OTHER = ("robot", "table")
PRINTED = ("book", "magazine", "box", "board", "laptop", "picture frame", "keyboard")     # can carry a printed mug; not "small flat object": it also names the real mug
WORDS = HOLDER + CLOTH + PEN + RIGID + OTHER
MUG_MIN = 0.2
HOLDERS = HOLDER + ("glass", "holder", "jar", "pot", "can", "container", "vase")      # VLM names of a thing another one can stand in
PEN_IN_MIN = 0.2                    # smallest share of the pen inside the box of the mug (a line of the floor behind it: 0.12)
PEN_BAR = 0.6                       # a pen's mask fills its rotated box at least so far (else it is bent: pen + line of the floor, pen + handle)
ON_TABLE = 0.3                      # smallest share of a detection's box on the table top
AMAX = 0.12                         # share of the image: a larger box may be the table / floor, its mask decides (_large_ok)
RIM_MAX = 0.5                       # the table's mask covers more of the table top's border than this, also around an object; a cloth as long as the table less



def _rim(m, table, w=5):
    """Share of the table top's border (w px wide) covered by the mask"""
    t = np.pad(table.astype(np.uint8), 1)                # the border of the image counts as border of the table
    b = table & ~cv2.erode(t, np.ones((2 * w + 1, 2 * w + 1), np.uint8))[1:-1, 1:-1].astype(bool)
    return float((m & b).sum() / max(b.sum(), 1))


def _in(a, b):
    """Box a inside the clearly larger box b"""
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    aa, ab = (a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1])
    return i > 0.9 * aa and ab > 1.3 * aa


def _squarish(b, r=0.5):
    """A mug's box is not narrow: a white marker in the mug was itself called "mug" (box ratio 0.27)"""
    w, h = b[2] - b[0], b[3] - b[1]
    return min(w, h) > r * max(w, h)


def _largest(m):
    """Largest connected part of the mask (specks on the mug's handle gave the pen a wrong axis)"""
    k, lab, st, _ = cv2.connectedComponentsWithStats(cv2.morphologyEx(m.astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)), connectivity=4)
    return lab == 1 + int(st[1:, cv2.CC_STAT_AREA].argmax()) if k > 1 else np.zeros_like(m)


def _bar(m):
    """Share of the smallest rotated rectangle around the mask that is filled: near 1 for a straight pen, less with a piece of the handle"""
    ys, xs = np.nonzero(m)
    if len(ys) < 20:
        return 0.0
    w, h = cv2.minAreaRect(np.stack([xs, ys], 1).astype(np.float32))[1]
    return float(len(ys) / ((w + 1) * (h + 1)))


def _box_iou(m, b):
    ys, xs = np.nonzero(m)
    if not len(ys):
        return 0.0
    a = (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)
    i = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
    return i / ((a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - i)


class Front:
    def __init__(self, device="cuda"):
        self.d = device
        self.gp = AutoProcessor.from_pretrained(f"{ROOT}/gdino")
        self.g = AutoModelForZeroShotObjectDetection.from_pretrained(f"{ROOT}/gdino").to(device).eval()
        self.sp = Sam2Processor.from_pretrained(f"{ROOT}/sam2")
        self.s = Sam2Model.from_pretrained(f"{ROOT}/sam2").to(device).eval()
        self.vp = Sam2VideoProcessor.from_pretrained(f"{ROOT}/sam2")
        self.v = Sam2VideoModel.from_pretrained(f"{ROOT}/sam2").to(device).eval()

    @torch.inference_mode()
    def detect(self, rgb, thr=0.15, table=None, words=()):
        """-> [(score, word, box xyxy)] without robot / table, best first. Boxes over AMAX: only with the table top known, and if the mask in them
        lies on it and is not the table (before: none, so cloths over ~25 cm were never found, results/isaac/flatlab_bench)"""
        im = Image.fromarray(rgb)
        x = self.gp(images=im, text=". ".join(dict.fromkeys((*words, *WORDS))) + ".", return_tensors="pt").to(self.d)
        r = self.gp.post_process_grounded_object_detection(self.g(**x), x["input_ids"], threshold=thr, text_threshold=thr, target_sizes=[im.size[::-1]])[0]
        out = []
        for s, l, b in zip(r["scores"].tolist(), r.get("text_labels", r["labels"]), r["boxes"].tolist()):
            w = next((w for w in (*WORDS, *words) if w in l), None)
            if w and w not in OTHER and ((b[2] - b[0]) * (b[3] - b[1]) < AMAX * rgb.shape[0] * rgb.shape[1] or self._large_ok(rgb, b, table)):
                out.append((s, w, b))
        return sorted(out, key=lambda t: -t[0])

    def _large_ok(self, rgb, b, table):
        if table is None:
            return False
        m = self.mask(rgb, b)
        return bool(m.sum() > 50 and (m & table).sum() > 0.5 * m.sum() and _rim(m, table) < RIM_MAX)

    def second_look(self, rgb, table, thr=0.1):
        """Nothing found on the table: only the table top, the rest painted in its median colour (the robot hand took all the attention;
        2 of the 3 missed of 302 scenes with camera errors found)"""
        ys, xs = np.nonzero(table)
        x0, y0, x1, y1 = xs.min(), ys.min(), xs.max() + 1, ys.max() + 1
        im = rgb.copy()
        im[~table] = np.median(rgb[table], 0)
        return [(s, w, [b[0] + x0, b[1] + y0, b[2] + x0, b[3] + y0]) for s, w, b in self.detect(np.ascontiguousarray(im[y0:y1, x0:x1]), thr, table[y0:y1, x0:x1])]

    @torch.inference_mode()
    def mask(self, rgb, box, neg=None):
        """neg: image points that do not belong to the object (the robot hand)"""
        kw = {} if neg is None or not len(neg) else dict(input_points=[[[list(map(float, q)) for q in neg]]], input_labels=[[[0] * len(neg)]])
        x = self.sp(images=Image.fromarray(rgb), input_boxes=[[list(map(float, box))]], return_tensors="pt", **kw).to(self.d)
        o = self.s(**x, multimask_output=False)
        return self.sp.post_process_masks(o.pred_masks.cpu(), x["original_sizes"].cpu())[0][0, 0].numpy().astype(bool)

    @torch.inference_mode()
    def best_mask(self, rgb, box, pen=False):
        """SAM's usual mask or one of its three alternatives: the one that fills the detector's box best (pen: and is a straight bar).
        The usual one was sometimes only the inner floor of the mug, or a disc of it instead of the pen"""
        x = self.sp(images=Image.fromarray(rgb), input_boxes=[[list(map(float, box))]], return_tensors="pt").to(self.d)
        c = [self.mask(rgb, box)] + list(self.sp.post_process_masks(self.s(**x, multimask_output=True).pred_masks.cpu(), x["original_sizes"].cpu())[0][0].numpy().astype(bool))
        c = [_largest(m) for m in c]
        v = [_box_iou(m, box) * (_bar(m) if pen else 1.0) for m in c]
        k = int(np.argmax(v))
        return c[k] if v[k] > v[0] + 0.05 else c[0]

    @torch.inference_mode()
    def object_mask(self, rgb, box, table=None):
        """Mask in a box known to hold the object (VLM). SAM's usual mask was the table under or around a large cloth: then the alternative (also with
        points around the middle of the box) that covers the middle of the box, is not the table and fills the box best"""
        m = self.mask(rgb, box)
        cx, cy, w, h = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2, box[2] - box[0], box[3] - box[1]
        mid = np.s_[int(cy - h / 10):int(cy + h / 10) + 1, int(cx - w / 10):int(cx + w / 10) + 1]
        if table is None or _rim(m, table) < RIM_MAX and _box_iou(m, box) > 0.7 and m[mid].mean() > 0.5:
            return m
        c, P = [m], [[cx + i * w, cy + j * h] for i, j in ((0, 0), (-0.2, 0), (0.2, 0), (0, -0.2), (0, 0.2))]
        bx = dict(input_boxes=[[list(map(float, box))]])
        for kw in (bx, *(dict(input_points=[[q]], input_labels=[[[1] * len(q)]], **k) for q in ([P[0]], P) for k in (bx, {}))):
            x = self.sp(images=Image.fromarray(rgb), return_tensors="pt", **kw).to(self.d)
            c += list(self.sp.post_process_masks(self.s(**x, multimask_output=True).pred_masks.cpu(), x["original_sizes"].cpu())[0][0].numpy().astype(bool))
        c = [q for q in map(_largest, c) if q.sum() > 50]
        return max(c, key=lambda q: _box_iou(q, box) - (_rim(q, table) >= RIM_MAX) - (q[mid].mean() < 0.5), default=m)

    @torch.inference_mode()
    def pen_in(self, rgb, mug):
        """Second look: a pen in the enlarged crop around the mug (on the whole image the mug box hides it: 11 of 20 found, 20 of 20 here)"""
        H, W = rgb.shape[:2]
        cx, cy, s = (mug[0] + mug[2]) / 2, (mug[1] + mug[3]) / 2, 1.2 * max(mug[2] - mug[0], mug[3] - mug[1])
        x0, y0, x1, y1 = int(max(cx - s, 0)), int(max(cy - s, 0)), int(min(cx + s, W)), int(min(cy + s, H))
        im = Image.fromarray(rgb[y0:y1, x0:x1]).resize((2 * (x1 - x0), 2 * (y1 - y0)))
        x = self.gp(images=im, text="pen.", return_tensors="pt").to(self.d)
        r = self.gp.post_process_grounded_object_detection(self.g(**x), x["input_ids"], threshold=0.05, text_threshold=0.05, target_sizes=[im.size[::-1]])[0]
        area, bent = (mug[2] - mug[0]) * (mug[3] - mug[1]), []
        for i in r["scores"].argsort(descending=True).tolist():
            b = r["boxes"][i].tolist()
            b = [x0 + b[0] / 2, y0 + b[1] / 2, x0 + b[2] / 2, y0 + b[3] / 2]
            ov = max(0, min(b[2], mug[2]) - max(b[0], mug[0])) * max(0, min(b[3], mug[3]) - max(b[1], mug[1]))
            if ov > 0.7 * area:                          # the box is the mug itself
                continue
            m = self.best_mask(rgb, b, pen=True)
            ys, xs = np.nonzero(m)
            # the pen stands in the mug: else it was the white leg of the robot mount behind it (2 of 50, e2e_vision/test_v5)
            if len(ys) and np.mean((xs >= mug[0]) & (xs <= mug[2]) & (ys >= mug[1]) & (ys <= mug[3])) >= PEN_IN_MIN:
                if _bar(m) >= PEN_BAR:
                    return self._to_tip(rgb, m, mug), float(r["scores"][i])
                bent.append((_bar(m), m, float(r["scores"][i])))
        if bent:                                         # no straight candidate: the straightest
            _, m, s = max(bent, key=lambda t: t[0])
            return self._to_tip(rgb, m, mug), s
        return None, 0.0

    def _to_tip(self, rgb, m, mug, ext=30, pad=4):
        """The detector's box often ends before a light pen tip (up to 5 cm short): ask SAM again with the box lengthened by ext px along the
        pen, away from the mug; kept only if the result is the old mask with a thin continuation (saved scenes: tip > 4 px short in 5 -> 0 of 83)"""
        ys, xs = np.nonzero(m)
        Q = np.stack([xs, ys], 1).astype(float)
        c = Q.mean(0)
        e = np.linalg.svd(Q - c, full_matrices=False)[2][0]
        if e @ (c - np.array([(mug[0] + mug[2]) / 2, (mug[1] + mug[3]) / 2])) < 0:
            e = -e
        n = np.array([-e[1], e[0]])
        top, w = ((Q - c) @ e).max(), np.ptp(np.percentile((Q - c) @ n, [5, 95]))
        tip = c + e * (top + ext)
        new = _largest(self.mask(rgb, [min(xs.min(), tip[0]) - pad, min(ys.min(), tip[1]) - pad, max(xs.max(), tip[0]) + pad, max(ys.max(), tip[1]) + pad]))
        yn, xn = np.nonzero(new)
        if (new & m).sum() < 0.9 * m.sum() or _bar(new) < _bar(m) - 0.03:      # not the pen, or with the mug's handle / a line of the floor
            return m
        q = np.stack([xn, yn], 1) - c
        far = q @ e > top
        return m if far.any() and (np.abs(q @ n)[far].max() > w or (q @ e).max() > top + 2.5 * ext) else new

    @torch.inference_mode()
    def start(self, rgb, mask):
        """Track the object of `mask` through the next images of this camera (SAM 2 video memory) -> session"""
        x = self.vp(images=Image.fromarray(rgb), return_tensors="pt").to(self.d)
        ses = self.vp.init_video_session(inference_device=self.d, video_storage_device="cpu", dtype=torch.float32)
        self.vp.add_inputs_to_inference_session(ses, frame_idx=0, obj_ids=1, input_masks=mask, original_size=x.original_sizes[0])
        self.v(inference_session=ses, frame=x.pixel_values[0])
        return ses

    @torch.inference_mode()
    def track(self, rgb, ses):
        """-> mask, score (<= 0: the object is not visible, empty mask). Replaces the detection near the previous box, which lost white plates
        under the white hand and then returned the empty table (e2e_vision/test_v3); saved images: 0 of 128 masks below IoU 0.8"""
        x = self.vp(images=Image.fromarray(rgb), return_tensors="pt").to(self.d)
        o = self.v(inference_session=ses, frame=x.pixel_values[0])
        m = self.vp.post_process_masks([o.pred_masks], original_sizes=x.original_sizes, binarize=True)[0][0, 0].cpu().numpy().astype(bool)
        s = float(ses.output_dict_per_obj[0]["non_cond_frame_outputs"][o.frame_idx]["object_score_logits"])
        return (m if s > 0 else np.zeros_like(m)), s

    def from_scene(self, rgb, items, mode="", table=None, locate=None):
        """Object (and holder) from a VLM's list [(name, box)] of what is on the table (vlm_locate.scene); None: no usable box, the detector looks.
        locate: the question for the one object, asked when the list is not clear: it gave the legs of shorts as two cloths and called long scarves table"""
        def on(m):
            return m.sum() > 50 and (table is None or (m & table).sum() > ON_TABLE * m.sum() and _rim(m, table) < RIM_MAX)
        items = [(w, b) for w, b in items if "robot" not in w and (table is None or table[int(b[1]):int(b[3]) + 1, int(b[0]):int(b[2]) + 1].mean() > ON_TABLE)]
        mug = None if mode == "object" else next(((w, b) for w, b in items if any(h in w for h in HOLDERS) and _squarish(b)), None)
        if mug:
            x0, y0, x1, y1 = mug[1]
            best = (0.0, None, None)
            for w, b in items:
                if b is mug[1] or min(b[2], x1) <= max(b[0], x0) or min(b[3], y1) <= max(b[1], y0):
                    continue
                m = self.best_mask(rgb, b, pen=True)
                ys, xs = np.nonzero(m)
                if len(ys) and np.mean((xs >= x0) & (xs <= x1) & (ys >= y0) & (ys <= y1)) >= PEN_IN_MIN and _bar(m) > best[0]:
                    best = (_bar(m), m, w)
            if best[0] >= PEN_BAR:
                pen, w = self._to_tip(rgb, best[1], mug[1]), best[2]
            else:                                        # no straight thing in it: the enlarged look of the detector
                pen, w = self.pen_in(rgb, mug[1])[0], "pen"
            if pen is not None:
                return dict(cls="pen_holder", word="vlm: " + w, score=1.0, obj=pen, fix=self.best_mask(rgb, mug[1]) & ~pen)
        if mode == "pen_holder":
            return None
        if locate and (len(items) != 1 or "table" in items[0][0]):
            b, w = locate(rgb)[:2]
            items = ([(w, b)] if b else []) + items
        for w, b in items:
            m = self.object_mask(rgb, b, table)
            if on(m):
                return dict(cls="object", word="vlm: " + w, score=1.0, obj=m, fix=None)
        return None

    def __call__(self, rgb, mode="", table=None, locate=None, scene=None):
        """-> dict(cls: pen_holder | object | none, word, score, obj, fix); plate / flat: rim height (e2e), cloth: Material.is_cloth.
        mode: class already known (first image of the episode), '' = decide. table: mask of the table top in the image, from the calibration:
        detections beside it are not the object (robot hand taken for a mug, its finger pad for a pen: white plate on a light table).
        locate: rgb -> (box, name, ...) from a VLM (tools/vlm_locate.py) in place of the detector's best box; the mug and its pen stay with the detector.
        scene: rgb -> [(name, box)] from a VLM: everything from its boxes, the detector (with its names too) only if they give nothing"""
        words = ()
        if scene:
            items = scene(rgb)
            o = self.from_scene(rgb, items, mode, table, locate)
            if o:
                return o
            words = tuple(w for w in dict.fromkeys(w for w, _ in items) if w not in WORDS and re.fullmatch(r"[a-z][a-z -]{1,30}", w))
        D = self.detect(rgb, table=table, words=words)
        if table is not None:
            D = [d for d in D if table[max(int(d[2][1]), 0):int(d[2][3]) + 1, max(int(d[2][0]), 0):int(d[2][2]) + 1].mean() > ON_TABLE] or self.second_look(rgb, table)
        none = np.zeros(rgb.shape[:2], bool)
        # mode: the class found at the start of the episode. Without it the robot hand over the object was taken for a mug (e2e_vision/test_v1)
        mug = None if mode == "object" else next((d for d in D if d[1] in HOLDER and _squarish(d[2]) and (d[0] > MUG_MIN or mode == "pen_holder")), None)
        if mug and not mode and any(d[1] in PRINTED and d[0] > mug[0] and _in(mug[2], d[2]) for d in D):
            mug = None                                   # a picture printed on a box or magazine (3 of 251 scenes; 0 of 84 real mugs)
        if mode == "pen_holder" and not mug:
            return dict(cls="none", word=None, score=0.0, obj=none, fix=None)     # not only the first: a pen across the mug scores higher
        pen, s = self.pen_in(rgb, mug[2]) if mug else (None, 0.0)
        if mug and (pen is not None or mode):
            obj = pen if pen is not None else none
            return dict(cls="pen_holder", word="pen" if pen is not None else None, score=s, obj=obj, fix=self.best_mask(rgb, mug[2]) & ~obj)
        # pens stand in a mug in these scenes; "pen" alone was a board's handle. A "mug" with nothing in it is another object (hub of a CD,
        # white plate): used only if nothing else is found
        D = [d for d in D if d[1] not in PEN + HOLDER] or ([mug] if mug else [])
        if locate and not scene:
            b, w = locate(rgb)[:2]
            m = self.object_mask(rgb, b, table) if b else none
            if m.sum() > 50 and (table is None or (m & table).sum() > 0.5 * m.sum() and _rim(m, table) < RIM_MAX):
                return dict(cls="object", word="vlm: " + w, score=1.0, obj=m, fix=None)      # else: the detector
        if not D:
            return dict(cls="none", word=None, score=0.0, obj=none, fix=None)
        s, w, b = D[0]
        return dict(cls="object", word=w, score=s, obj=self.mask(rgb, b), fix=None)


class Material:
    """Cloth or rigid? Yes/no question to a VLM on the object crop (Qwen3-VL-4B, the language model inside the Robometer weights)."""
    Q = ("What is the object lying on the table? A: cloth, towel or scarf. B: a rigid object such as a book, box, board, plate or device. "
         "Answer A or B.")

    def __init__(self, device="cpu"):
        from robometer_model import Robometer
        self.r, self.d = Robometer(device, torch.bfloat16), device
        self.E = self.r.model.language_model.embed_tokens.weight.detach()
        tk = self.r.proc.tokenizer
        self.a, self.b = tk.encode("A")[0], tk.encode("B")[0]

    @torch.no_grad()
    def is_cloth(self, rgb, mask, pad=25):
        """-> logit(cloth) - logit(rigid)"""
        ys, xs = np.nonzero(mask)
        im = Image.fromarray(rgb[max(ys.min() - pad, 0):ys.max() + pad, max(xs.min() - pad, 0):xs.max() + pad])
        k = 448 / max(im.size)
        im = im.resize((max(round(im.width * k / 32), 1) * 32, max(round(im.height * k / 32), 1) * 32))
        t = f"<|im_start|>user\n<|vision_start|><|image_pad|><|vision_end|>{self.Q}<|im_end|>\n<|im_start|>assistant\n"
        x = self.r.proc(text=[t], images=[im], return_tensors="pt").to(self.d)
        h = self.r.model(**x).last_hidden_state[0, -1]
        return float((self.E[self.a] @ h).float() - (self.E[self.b] @ h).float())

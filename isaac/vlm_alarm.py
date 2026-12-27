"""Failure alarm between push rounds of skill L, optionally with a local VLM (ollama) that sees the camera image.

Alarm score = logistic(numeric log-odds of failure from RoundQ, and with use_vlm the VLM's Yes/No logits for five questions), fitted on
recorded rounds (tools/train_vlm_alarm.py); the threshold gives 5 % false alarms there. On an alarm the push plan is changed: the
candidate with the best mean Q_r at least MIN_DIST away from the current parameters, without RoundQ's lower-bound test. The reaction is
the same with and without the VLM, so the two conditions differ only in who raises the alarm."""
import base64
import io
import json
import time
import urllib.request

import numpy as np
import torch
from learn_policy import RoundQ, round_feats

MIN_DIST = 0.3
URL = "http://localhost:11434/api/generate"
CTX = ("A robot hand pushes a thin flat object lying on a brown wooden table to the left, until it sticks out about 2 cm over the left "
       "table edge, and then pinches it there. The floor is blue. ")
QUESTIONS = {
    "fail": "Look at the current state. Will the robot fail at this task (object falls down, slips away or gets stuck)?",
    "fallen": "Has the object fallen off the table, so that it is no longer lying on the table?",
    "tip": "Is more than half of the object beyond the left table edge, so that it is about to tip over and fall?",
    "hidden": "Does the robot hand hide a part of the object from view?",
    "num": "Measured overhang beyond the edge: {over:.0f} mm (previous round {prev:.0f} mm), goal {goal:.0f} mm. The next push {mode}. "
           "Will the next push fail?",
}


def q_vars(over, prev, a):
    return dict(over=over, prev=prev, goal=10 + 30 * a[5],
                mode="presses on top of the object and drags it" if a[0] >= .5 else "pushes the object from behind")


def yes_no(img, q, model="qwen3-vl:4b"):
    """logit P(Yes) - P(No) of the first answer token, reasoning skipped; img: base64 png/jpg -> (logit, seconds)"""
    body = dict(model=model, raw=True, stream=False, images=[img], logprobs=True, top_logprobs=20, keep_alive="30m",
                options=dict(temperature=0, num_predict=1),
                prompt=f"<|im_start|>user\n[img-0]{CTX}{q} Answer with one word, Yes or No.<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n")
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request(URL, json.dumps(body).encode()), timeout=120))
    lp = {x["token"].strip().lower(): x["logprob"] for x in reversed(r["logprobs"][0]["top_logprobs"])}
    return lp.get("yes", -20.0) - lp.get("no", -20.0), time.time() - t


class AlarmQ(RoundQ):
    def __init__(self, policy, path, alarm_path, use_vlm):
        super().__init__(policy, path)
        self.m, self.use_vlm = json.load(open(alarm_path))["vlm" if use_vlm else "numeric"], use_vlm

    @torch.no_grad()
    def choose(self, k, over, over_prev, obs=None):
        a = super().choose(k, over, over_prev, obs)
        log = self.p.last.setdefault("alarm", [])
        if over >= 10.0 + 30.0 * a[5] - 4.0:            # goal met: no further push to change
            return a
        cand = np.concatenate([a[None], self.A])
        x = torch.from_numpy(round_feats(k, over, over_prev, self.scal0, cand))
        q = np.mean([torch.sigmoid(n(x)[:, 0]).numpy() for n in self.nets], 0)
        f, dt = [float(np.log((1 - q[0]) / q[0]))], 0.0
        if self.use_vlm:
            from PIL import Image
            b = io.BytesIO()
            Image.fromarray(np.asarray(obs["rgb"])[..., :3].astype(np.uint8)).save(b, "PNG")
            img, v = base64.b64encode(b.getvalue()).decode(), q_vars(over, over_prev, a)
            for n in QUESTIONS:
                s, t = yes_no(img, QUESTIONS[n].format(**v))
                f.append(s)
                dt += t
        s = self.m["b"][0] + float(np.dot(self.m["b"][1:], (np.array(f) - self.m["mean"]) / self.m["std"]))
        fire = s > self.m["thr"]
        log.append(dict(k=k, s=round(s, 3), fire=bool(fire), vlm_s=round(dt, 3), f=[round(z, 3) for z in f]))
        if fire:
            q[np.abs(cand - a).max(1) < MIN_DIST] = -1
            self.a = cand[int(np.argmax(q))]
        return self.a

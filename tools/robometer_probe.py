#!/usr/bin/env python3
"""Robometer on the recorded push rounds (same episodes as tools/vlm_probe.py): progress and success after every round.
  ~/musa_work/robometer/env/bin/python tools/robometer_probe.py <vlm_probe.jsonl> <out.jsonl> [--n-ok 160] [--shard i/n] [--limit N]
Resumable. One forward pass per episode (causal model: output at round k uses rounds 0..k only)."""
import argparse
import json
import os
import random
import time

import torch
from PIL import Image
from robometer_model import Robometer

p = argparse.ArgumentParser()
p.add_argument("probe")
p.add_argument("out")
p.add_argument("--n-ok", type=int, default=160)
p.add_argument("--shard", default="0/1")
p.add_argument("--limit", type=int, default=10 ** 9)
p.add_argument("--threads", type=int, default=0)
p.add_argument("--device", default="cpu")
p.add_argument("--task", default="Push the flat object over the edge of the table, then grasp it and lift it up")
a = p.parse_args()
if a.threads:
    torch.set_num_threads(a.threads)
E = {}
for r in map(json.loads, open(a.probe)):
    E[r["file"].rsplit("_", 1)[0]] = r
bad = sorted(k for k in E if not E[k]["success"])
ok = random.Random(0).sample(sorted(k for k in E if E[k]["success"]), a.n_ok)
items = bad + ok
random.Random(1).shuffle(items)
i, n = map(int, a.shard.split("/"))
done = {json.loads(l)["ep"] for l in open(a.out)} if os.path.exists(a.out) else set()
items = [x for x in items[i::n] if x not in done][:a.limit]
t = time.time()
m = Robometer(a.device, torch.float32 if a.device == "cpu" else torch.bfloat16)
print(f"loaded in {time.time() - t:.0f} s, {len(items)} episodes", flush=True)
with open(a.out, "a") as f:
    for x in items:
        fr = [Image.open(f"{x}_{k}.jpg") for k in range(E[x]["n_rounds"]) if os.path.exists(f"{x}_{k}.jpg")]
        t = time.time()
        prog, suc = m(fr, a.task)
        f.write(json.dumps(dict(ep=x, success=E[x]["success"], result=E[x]["result"], seed=E[x]["seed"], n=len(fr), n_rounds=E[x]["n_rounds"],
                                progress=prog, success_p=suc, s=round(time.time() - t, 2))) + "\n")
        f.flush()

#!/usr/bin/env python3
"""pi0.5-DROID (tools/run_vla_pilot.sh) against our system with the same commands (tools/run_command_pilot.sh), paired on object and seed.
  python tools/summarize_vla.py [results/isaac/pi05] [--clips]     --clips: <root>/clips/*.mp4, both side by side, 3 x speed"""
import json
import math
import os
import subprocess
import sys

arg = [x for x in sys.argv[1:] if x != "--clips"]
root = arg[0] if arg else "results/isaac/pi05"
# Success (user decision 2027-01-02): picked up at any moment, no holding time. max_height is the object's lowest point: above the table for rigid objects;
# for pens 0.03 = the mug's rim (PenEnv.object_height); cloth 1 = at least 30 % of it off the table, hand 8 cm up, fingers closed on it
LIFT = dict(flat=0.01, plate=0.01, pen=0.03, pen_hold=0.03, cloth=0.5)
FAM = (("flat", "pilot/flat"), ("plate", "pilot/plate"), ("pen", "pilot/pen"), ("pen_hold", "pen_hold/pen"), ("cloth", "pilot/cloth"))
INVALID = {("pen", 1004202): "arm thrown away by the simulator"}


def rows(f):
    return {(r["asset"], r["seed"]): r for r in map(json.loads, open(f + ".jsonl"))} if os.path.exists(f + ".jsonl") else {}


def picked(name, r):
    """Our rows have no max_height: held for 2 s implies picked up, and the one failure never moved (result infeasible)"""
    if "max_height" in r:
        return r["max_height"] > LIFT[name]
    assert r["success"] or r["result"] == "infeasible", r
    return bool(r["success"])


def clip(name, key, a, b):
    obj, seed = key[0].split("/")[-1], key[1]
    va, vb = (f"{root}/{dict(FAM)[name]}_{obj}_{seed}.mp4", f"{root}/ours/{name}_{obj}_{seed}.mp4")
    if not (os.path.exists(va) and os.path.exists(vb)):
        return print("no video:", name, obj, seed)
    os.makedirs(root + "/clips", exist_ok=True)
    bad = (name, seed) in INVALID
    ta = f"pi0.5-DROID - {'INVALID (simulator)' if bad else 'success' if picked(name, a) else 'fail'}"
    tb = f"Our system - {'success' if picked(name, b) else 'fail'}"
    sec = lambda v: float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", v], capture_output=True, text=True).stdout.strip().replace("N/A", "0") or 0)
    still = sec(vb) == 0                 # the robot did not try: no frame recorded
    if still:
        tb = "Our system - fail, did not try"
    src = ["-f", "lavfi", "-i", "color=c=0x202020:s=640x360:d=1:r=15"] if still else ["-i", vb]
    text = lambda s, c: f"drawtext=text='{s}':x=8:y=7:fontsize=17:fontcolor={c}"
    col = lambda ok: "0x7CFC00" if ok else "0xFF8C69"
    hold = "tpad=stop_mode=clone:stop_duration=60"
    f = (f"[0:v]setpts=PTS/3,fps=15,scale=640:320,setsar=1,pad=640:360:0:32:black,{text(ta, col(picked(name, a) and not bad))},{hold}[l];"
         f"[1:v]setpts=PTS/3,fps=15,scale=640:360,setsar=1,drawbox=0:0:640:32:black:fill,{text(tb, col(picked(name, b)))},{hold}[r];"
         f"[l][r]hstack,pad=1280:392:0:0:black,drawtext=text='{a['prompt']}   (3 x speed)':x=8:y=367:fontsize=17:fontcolor=white[o]")
    out = f"{root}/clips/{name}_{obj}_{seed}.mp4"
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", va, *src, "-filter_complex", f, "-map", "[o]", "-t", str(max(sec(va), 0 if still else sec(vb)) / 3 + 1),
                    "-pix_fmt", "yuv420p", "-crf", "30", "-preset", "slow", "-movflags", "+faststart", out], check=True)


tot = [0, 0, 0, 0, 0]
for name, f in FAM:
    A, B, old = rows(f"{root}/{f}"), rows(f"{root}/ours/{name}"), rows(f"{root}/../vlm_system/{name.split('_')[0]}_new")
    K = sorted(set(A) & set(B), key=lambda k: k[1])
    V = [k for k in K if (name, k[1]) not in INVALID]
    pa, pb = (sum(picked(name, R[k]) for k in V) for R in (A, B))
    held = sum(bool(A[k]["success"]) for k in V)
    print(f"{name:9s} pi0.5 {pa}/{len(V)} (held for 2 s: {held}) | ours {pb}/{len(V)} | ours without a command {sum(bool(old[k]['success']) for k in V if k in old)}/{sum(k in old for k in V)}")
    if name != "pen_hold":
        tot = [tot[0] + pa, tot[1] + pb, tot[2] + len(V), tot[3] + sum(picked(name, A[k]) and not picked(name, B[k]) for k in V), tot[4] + sum(picked(name, B[k]) and not picked(name, A[k]) for k in V)]
    for k in K:
        a, b = A[k], B[k]
        c = b.get("class_info") or {}
        print(f"    {k[0]:40s} {k[1]} '{a['prompt']}'{'' if a['prompt'] == b.get('command') else ' ours: ' + str(b.get('command'))} | pi0.5 {'OK' if picked(name, a) else 'fail'}{' held' if a['success'] else ''} max {a['max_height']:.3f}"
              f" closed {a['closed_steps']} | ours {b['result']} {b.get('selected')} {c.get('word')} vlm {c.get('vlm')} {INVALID.get((name, k[1]), '')}")
        if "--clips" in sys.argv:
            clip(name, k, a, b)
print(f"20 episodes without the invalid: pi0.5 {tot[0]}/{tot[2]}, ours {tot[1]}/{tot[2]}")
p, q = tot[3:]
print(f"only pi0.5 {p}, only ours {q}, exact McNemar p {min(1, 2 * sum(math.comb(p + q, i) for i in range(min(p, q) + 1)) / 2 ** (p + q)):.2g}")

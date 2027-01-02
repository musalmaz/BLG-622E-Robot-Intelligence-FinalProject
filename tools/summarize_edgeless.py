#!/usr/bin/env python3
"""Scenes without a usable near edge (tools/run_edgeless.sh), paired on object and seed. --clips: pi0.5-DROID | our system side by side, 4 x speed
  python tools/summarize_edgeless.py [results/isaac/edgeless] [--clips]"""
import json
import os
import subprocess
import sys

arg = [x for x in sys.argv[1:] if x != "--clips"]
root = arg[0] if arg else "results/isaac/edgeless"
INVALID = {("tray", "Mouse_Pad/Mouse_Pad1")}           # pi0.5: the simulator threw the object 15 m up; left out for all
WHO = ("ours", "pinch", "edges", "pi05")              # push only | skill A forced | with the check of the near edge (isaac/edges.py)
tot = {w: [0, 0, 0] for w in WHO}
for sc in ("wall", "closed", "far", "tray"):
    R = {w: {r["asset"]: r for r in map(json.loads, open(f"{root}/{w}_{sc}.jsonl"))} if os.path.exists(f"{root}/{w}_{sc}.jsonl") else {} for w in WHO}
    for w in WHO:
        V = [r for k, r in R[w].items() if (sc, k) not in INVALID]
        n = [sum(r["picked"] for r in V), sum(r["success"] for r in V), len(V)]
        tot[w] = [x + y for x, y in zip(tot[w], n)]
        print(f"{sc:7s} {w:6s} picked up {n[0]}/{n[2]}, held 2 s {n[1]}" + (f", force over 120 N {sum(r['f_ext_peak'] > 120 for r in V)}" if w != "pi05" else ""))
    for k in sorted(R["ours"]):
        print(f"    {k:24s}", "INVALID" if (sc, k) in INVALID else "       ", *(f"| {w}: {'PICKED' if R[w][k]['picked'] else '-':6s} {R[w][k]['max_height']:.3f} {R[w][k].get('result', '')}" for w in WHO if k in R[w]))
    if "--clips" in sys.argv:
        os.makedirs(root + "/clips", exist_ok=True)
        for k in R["ours"]:
            t = f"{k.split('/')[1]}_{R['ours'][k]['seed']}"
            va, vb, ok = f"{root}/pi05_{sc}_{t}.mp4", f"{root}/ours_{sc}_{t}.mp4", [R[w][k]["picked"] for w in ("pi05", "ours")]
            sec = max(float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", v], capture_output=True, text=True).stdout) for v in (va, vb))
            la = [f"pi0.5-DROID - {'INVALID (simulator)' if (sc, k) in INVALID else 'picked up' if ok[0] else 'fail'}", f"Our system - {'picked up' if ok[1] else 'fail'}"]
            text = lambda s, c: f"drawtext=text='{s}':x=8:y=7:fontsize=17:fontcolor={c}"
            col = ["0x7CFC00" if "picked" in s else "0xFF8C69" for s in la]
            hold = "tpad=stop_mode=clone:stop_duration=200"
            f = (f"[0:v]setpts=PTS/4,fps=15,scale=640:320,setsar=1,pad=640:360:0:32:black,{text(la[0], col[0])},{hold}[l];[1:v]setpts=PTS/4,fps=15,scale=640:360,setsar=1,"
                 f"drawbox=0:0:640:32:black:fill,{text(la[1], col[1])},{hold}[r];[l][r]hstack,pad=1280:392:0:0:black,drawtext=text='scene {sc}, {R['pi05'][k]['prompt']}   (4 x speed)':x=8:y=367:fontsize=17:fontcolor=white[o]")
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", va, "-i", vb, "-filter_complex", f, "-map", "[o]", "-t", str(sec / 4 + 1), "-pix_fmt", "yuv420p", "-crf", "30",
                            "-preset", "medium", "-movflags", "+faststart", f"{root}/clips/{sc}_{t}.mp4"], check=True)
print("all scenes:", ", ".join(f"{w} {v[0]}/{v[2]} (held {v[1]})" for w, v in tot.items()))

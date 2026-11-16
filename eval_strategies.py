"""Faz 7: oracle algiyla her stratejiyi ayni tohumlarda calistirir; en iyi strateji (RQ4 referansi) buradan cikar.
Devam edilebilir: results/faz7/strategies.jsonl. Bellek sizintisi nedeniyle --max-new bolumden sonra cikar, 'done' yazar."""
import argparse, json, os, sys
os.environ.setdefault("MUJOCO_GL", "egl")   # must precede the robosuite/mujoco imports (noisy_depth renders off-screen)
from pathlib import Path

from thinobj.config import load_config
from thinobj.control.oracle import run_oracle_episode
from thinobj.experiments.runner import make_env
from thinobj.planner.strategies import STRATEGY_PRESETS, overrides

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=30, help="episodes per (shape, thickness, strategy)")
p.add_argument("--thick", type=int, nargs="+", default=[2, 3, 5, 7, 10])
p.add_argument("--seed0", type=int, default=500000)
p.add_argument("--max-new", type=int, default=40)
p.add_argument("--out", default="results/faz7/strategies.jsonl")
p.add_argument("--fracs", type=float, nargs="+", default=None, help="ince overhang_frac taramasi (strateji adi frac_<x>); verilmezse kutuphane")
p.add_argument("--grips", type=float, nargs="+", default=None, help="Faz 7b: geri besleme modu, kavrama tasmasi (mm) taramasi (strateji adi grip_<mm>)")
p.add_argument("--perception", default="oracle", choices=["oracle", "noisy_depth"])
p.add_argument("--scale", type=float, nargs=2, default=None, help="env.thin.size_scale_range (varsayilan 0.85 1.15); genelleme icin farkli aralik")
a = p.parse_args()

path = Path(a.out)
path.parent.mkdir(parents=True, exist_ok=True)
done = set()
if path.exists():
    for l in path.read_text().splitlines():
        r = json.loads(l)
        done.add((r["shape"], r["thickness_mm"], r["strategy"], r["seed"]))
STRATS = [f"grip_{g:g}" for g in a.grips] if a.grips else [f"frac_{f:g}" for f in a.fracs] if a.fracs else list(STRATEGY_PRESETS)
def ov(name):
    return ["control.overhang_mode=adaptive", f"control.overhang_frac={name[5:]}"] if name.startswith("frac_") else overrides(name)
envs, new = {}, 0
for shape in ("box", "disk"):
    for th in a.thick:
        for strat in STRATS:
            for e in range(a.n):
                seed = a.seed0 + e
                if (shape, th, strat, seed) in done:
                    continue
                if new >= a.max_new:
                    print("max-new reached", flush=True)
                    os._exit(0)
                new += 1
                k = (shape, th, strat)
                if k not in envs:
                    for _, (_, old) in envs.items():
                        old.close()
                    envs.clear()
                    cfg = load_config("configs/oracle.yaml", [f"env.thin.thickness_mm={th}", f"env.thin.shape={shape}",
                                                               f"ablation.perception={a.perception}", *ov(strat),
                                                               *([f"env.thin.size_scale_range=[{a.scale[0]},{a.scale[1]}]"] if a.scale else [])])
                    envs[k] = (cfg, make_env(cfg))
                cfg, env = envs[k]
                r = run_oracle_episode(env, cfg, seed=seed, max_steps=1500)
                row = dict(shape=shape, thickness_mm=th, strategy=strat, seed=seed, success=r["success"], result=r["result"], steps=r["steps"])
                with open(path, "a") as f:
                    f.write(json.dumps(row) + "\n")
                print(f"{shape} {th}mm {strat:20s} seed {seed} {'OK  ' if r['success'] else 'FAIL'} {r['result']}", flush=True)
print("done", flush=True)

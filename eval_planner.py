"""Faz 7: planlayici karsilastirmasi (tam sistem: gurultulu derinlik + ogrenilmis izleyici + kapali cevrim + planlayici).
Kosullar: fixed_mid (planlayicisiz, tek strateji) | rule | vlm | best (oracle taramasinin hucre basina en iyi stratejisi: RQ4 referansi).
Devam edilebilir: results/faz7/plan_<cond>.jsonl; bellek sizintisi icin --max-new bolumde cikar, bitince 'done' yazar."""
import argparse, json, os
os.environ.setdefault("MUJOCO_GL", "egl")
from pathlib import Path

from thinobj.config import load_config
from thinobj.control.arm import ArmController
from thinobj.control.fsm import Ctx
from thinobj.control.recovery import make_fsm
from thinobj.env.pools import override as pool_override
from thinobj.env.scenarios import override as scenario_override
from thinobj.experiments.runner import make_env
from thinobj.planner.planner import RulePlanner, VLMPlanner
from thinobj.planner.runtime import Replanner, apply_strategy, scene_info
from thinobj.planner.strategies import FSM_STRATEGY

p = argparse.ArgumentParser()
p.add_argument("--cond", required=True, choices=["fixed_mid", "fixed_shallow", "fixed_frac", "fixed_grip", "slide_fixed", "rule", "rule_nogeom", "rule_frac", "vlm", "vlm_noimg", "vlm_frac", "vlm_frac_noimg", "best"])
p.add_argument("--frac", type=float, default=0.5, help="fixed_frac: sabit overhang_frac")
p.add_argument("--fixed-mm", type=float, default=14.0, help="slide_fixed: constant overhang target (mm), the FlatLab Slide-like baseline")
p.add_argument("--grip", type=float, default=20.0, help="fixed_grip: feedback mode, overhang_grip (mm)")
p.add_argument("--perception", default="noisy_depth", choices=["oracle", "noisy_depth", "sgbm", "ffs"], help="algi modu (sgbm/ffs: stereo eslestirme, maske simulasyondan)")
p.add_argument("--monitor", default="learned", choices=["learned", "rule", "none"], help="hata izleyicisi (ablation.monitor)")
p.add_argument("--no-recovery", action="store_true", help="ablation: no closed-loop correction (StrategyFSM)")
p.add_argument("--open-loop", action="store_true", help="baseline: perceive once, push the computed distance, no re-measure/verify/grasp check; implies no recovery and no monitor")
p.add_argument("--no-torque", action="store_true", help="ablation: joint torques hidden from the monitor")
p.add_argument("--no-width", action="store_true", help="ablation: gripper opening hidden from monitor and grasp check")
p.add_argument("--pool", default=None, help="FlatLab asset pool (thinobj.env.pools.POOLS: seen, unseen_instance, unseen_class, unseen_all, knife); box only")
p.add_argument("--config", default="configs/oracle.yaml", help="base config (nihai sistem: configs/final.yaml)")
p.add_argument("--scenario", default="empty", choices=["basic", "empty", "broad", "surround"], help="DexDiff-like scenario (thinobj/env/scenarios.py)")
p.add_argument("--set", nargs="*", default=[], help="extra config overrides, e.g. env.thin.robot_base_xy=[0,0.62]")
p.add_argument("--shapes", nargs="+", default=["box", "disk"])
p.add_argument("--n", type=int, default=20, help="episodes per (shape, thickness)")
p.add_argument("--thick", type=int, nargs="+", default=[2, 3, 5, 7, 10])
p.add_argument("--seed0", type=int, default=600000)
p.add_argument("--max-new", type=int, default=25)
p.add_argument("--max-steps", type=int, default=2400)
p.add_argument("--best-table", default="results/faz7/best_by_cell.json")
p.add_argument("--model", default="gemma3:latest", help="vlm / vlm_noimg: Ollama model")
p.add_argument("--gpu-layers", type=int, default=0, help="Ollama num_gpu (0 = CPU; the simulator is using the GPU)")
p.add_argument("--out-dir", default="results/faz7")
a = p.parse_args()
if a.open_loop:
    a.no_recovery, a.monitor = True, "none"
    assert a.perception != "oracle", "open-loop needs a perception mode (oracle state is always the ground truth)"

tag = a.cond + ("_f%g" % a.frac if a.cond == "fixed_frac" else "") + ("_g%g" % a.grip if a.cond == "fixed_grip" else "") + ("_m%g" % a.fixed_mm if a.cond == "slide_fixed" else "") + ("" if a.perception == "noisy_depth" else "_" + a.perception) + ("_" + a.model.replace(":", "-").replace("/", "-") if a.cond.startswith("vlm") else "")
path = Path(a.out_dir) / f"plan_{tag}.jsonl"
path.parent.mkdir(parents=True, exist_ok=True)
done = set()
if path.exists():
    done = {(r["shape"], r["thickness_mm"], r["seed"]) for r in map(json.loads, path.read_text().splitlines())}
best = json.load(open(a.best_table)) if a.cond == "best" else None
planner = None
if a.cond == "rule":
    planner = RulePlanner()
elif a.cond == "rule_nogeom":                    # ablation: no measured shape -> the default strategy for every object
    planner = RulePlanner(by_shape={})
elif a.cond == "rule_frac":
    planner = RulePlanner(mode="frac")
elif a.cond.startswith("vlm"):
    planner = VLMPlanner(model=a.model, backend="ollama", ollama_gpu_layers=a.gpu_layers, use_image=not a.cond.endswith("noimg"),
                         timeout=900, mode="frac" if "frac" in a.cond else "library")

env_cache, new = {}, 0
for shape in a.shapes:
    for th in a.thick:
        for e in range(a.n):
            seed = a.seed0 + e
            if (shape, th, seed) in done:
                continue
            if new >= a.max_new:
                print("max-new reached", flush=True)
                os._exit(0)
            new += 1
            if (shape, th) not in env_cache:
                for _, (_, old) in env_cache.items():
                    old.close()
                env_cache.clear()
                cfg = load_config(a.config, [f"env.thin.thickness_mm={th}", f"env.thin.shape={shape}",
                                                           *(["ablation.perception=" + a.perception] if a.perception in ("oracle", "noisy_depth") else
                                                             ["ablation.perception=stereo", f"perception.stereo_method={a.perception}"]),
                                                           *(pool_override(a.pool) if a.pool else []), *scenario_override(a.scenario), *a.set, f"ablation.monitor={a.monitor}",
                                                           f"ablation.recovery_on={str(not a.no_recovery).lower()}",
                                                           f"ablation.use_torque={str(not a.no_torque).lower()}",
                                                           f"ablation.use_gripper_width={str(not a.no_width).lower()}",
                                                           f"control.open_loop={str(a.open_loop).lower()}"])
                env_cache[(shape, th)] = (cfg, make_env(cfg))
            cfg, env = env_cache[(shape, th)]
            env.reseed(seed)
            obs = env.reset()
            ctx = Ctx(env, cfg, ArmController(env, cfg), obs, seed=seed)
            rp = None
            if a.cond == "fixed_frac":
                chosen = [f"frac_{a.frac:g}"]
                apply_strategy(cfg, chosen[0])
            elif a.cond == "slide_fixed":
                chosen = [f"fixed_{a.fixed_mm:g}"]
                apply_strategy(cfg, chosen[0])
            elif a.cond == "fixed_grip":
                chosen = [f"grip_{a.grip:g}"]
                apply_strategy(cfg, chosen[0])
            elif a.cond.startswith("fixed_"):
                chosen = ["slide_pinch_" + a.cond[6:]]
                apply_strategy(cfg, chosen[0])
            elif a.cond == "best":
                apply_strategy(cfg, best[f"{shape}_{th}"])
                chosen = [best[f"{shape}_{th}"]]
            else:
                rp = Replanner(ctx, planner)
            fsm = make_fsm(ctx, FSM_STRATEGY, replanner=rp)      # izleyici (torch/CUDA) ilk algidan ONCE kurulmali: aksi halde EGL baglami bozulur
            if rp is not None:
                rp.initial()
            steps = 0
            while steps < a.max_steps:
                act = fsm.step()
                if act is None:
                    break
                obs, *_ = env.step(act)
                ctx.obs = obs
                steps += 1
            ok = bool(env._check_success())
            row = dict(shape=shape, thickness_mm=th, seed=seed, cond=a.cond, success=ok, result=fsm.result, steps=steps,
                       asset=getattr(env, "obj_info", {}).get("asset", ""),
                       strategies=(rp.tried if rp else chosen), plans=(rp.plans if rp else []), log=getattr(fsm, "log", []))
            with open(path, "a") as f:
                f.write(json.dumps(row) + "\n")
            print(f"{a.cond} {shape} {th}mm seed {seed} {'OK  ' if ok else 'FAIL'} {str(fsm.result):22s} {','.join(row['strategies'])}", flush=True)
for _, (_, old) in env_cache.items():
    old.close()
print("done", flush=True)
